import base64
import math
from datetime import datetime
import requests
from django.conf import settings


class MpesaError(Exception):
    pass

def base_url():
    if settings.MPESA_ENV == 'sandbox':
        return 'https://sandbox.safaricom.co.ke'
    return 'https://api.safaricom.co.ke'


def format_phone(phone):


    phone = phone.strip().replace(' ', '').replace('+', '')
    if phone.startswith('0'):
        phone = '254' + phone[1:]
    if not (phone.startswith('254') and len(phone) == 12 and phone.isdigit()):
        raise MpesaError('Enter a valid phone number like 0712345678.')
    return phone


def get_access_token():
    try:
        response = requests.get(
        f'{base_url()}/oauth/v1/generate?grant_type=client_credentials',
        auth=(settings.MPESA_CONSUMER_KEY,
              settings.MPESA_CONSUMER_SECRET),
        timeout=30,
        )
        response.raise_for_status()
        return response.json()['access_token']
    except (requests.RequestException, KeyError, ValueError) as exc:
        raise MpesaError('Could not get M-Pesa access token. Check your keys.') from exc

def start_payment(sale):

    # Simulation mode: pretend Safaricom accepted the request
    if settings.MPESA_SIMULATE:
        return f'SIMULATED-{sale.id}'
    phone = format_phone(sale.customer_phone)
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    raw_password = f'{settings.MPESA_SHORTCODE}{settings.MPESA_PASSKEY}{timestamp}'
    password = base64.b64encode(raw_password.encode()).decode()
    payload = {
        'BusinessShortCode': settings.MPESA_SHORTCODE,
        'Password': password,
        'Timestamp': timestamp,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': math.ceil(sale.total_amount),
        'PartyA': phone,
        'PartyB': settings.MPESA_SHORTCODE,
        'PhoneNumber': phone,
        'CallBackURL': settings.MPESA_CALLBACK_URL,
        'AccountReference': f'DUKA{sale.id}',
        'TransactionDesc': f'Sale {sale.id}',
    }
    headers = {'Authorization': f'Bearer {get_access_token()}'}
    try:
        response = requests.post(
            f'{base_url()}/mpesa/stkpush/v1/processrequest',
            json=payload,
            headers=headers,
            timeout=30,
        )
        data = response.json()
        print('DARAJA RESPONSE:', data)
    except (requests.RequestException, ValueError) as exc:
        raise MpesaError('Could not reach M-Pesa. Try again.') from exc
    if data.get('ResponseCode') != '0':
        raise MpesaError(data.get('errorMessage') or
                         data.get('ResponseDescription') or 'M-Pesa rejected the request.')
    return data['CheckoutRequestID']
