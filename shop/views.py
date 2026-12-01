from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, ProtectedError, Sum
from django.utils import timezone
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Product, Sale, SaleItem
from .mpesa import MpesaError, start_payment
from .permissions import IsOwner, IsOwnerOrReadOnly, IsShopMember
from .serializers import (
    AttendantSerializer, ProductSerializer, RegisterSerializer,
    SaleCreateSerializer, SaleSerializer,
)


def complete_sale(sale, receipt=''):
    # Marks a sale as paid and reduces stock. Safe to call twice.
    if sale.status == 'paid':
        return
    with transaction.atomic():
        for item in sale.items.select_related('product'):
            product = item.product
            product.quantity = max(product.quantity - item.quantity, 0)
            product.save()
        sale.status = 'paid'
        if receipt:
            sale.mpesa_receipt = receipt
        sale.save()


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Account created.'}, status=status.HTTP_201_CREATED)


class MeView(APIView):
    permission_classes = [IsShopMember]

    def get(self, request):
        profile = request.user.profile
        return Response({
            'id': request.user.id,
            'username': request.user.username,
            'role': profile.role,
            'shop_name': profile.shop.name,
        })


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [IsOwnerOrReadOnly]

    def get_queryset(self):
        shop = self.request.user.profile.shop
        queryset = Product.objects.filter(shop=shop)
        search = self.request.query_params.get('search')
        if search:
            queryset = queryset.filter(name__icontains=search)
        return queryset

    def perform_create(self, serializer):
        serializer.save(shop=self.request.user.profile.shop)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'detail': 'This product has sales history and cannot be deleted. Set its quantity to 0 instead.'},
                status=status.HTTP_400_BAD_REQUEST,
            )


class SaleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = SaleSerializer
    permission_classes = [IsShopMember]

    def get_queryset(self):
        profile = self.request.user.profile
        queryset = (
            Sale.objects.filter(shop=profile.shop)
            .select_related('attendant')
            .prefetch_related('items__product')
        )
        if profile.role == 'attendant':
            queryset = queryset.filter(attendant=self.request.user)
        return queryset

    def create(self, request):
        input_serializer = SaleCreateSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        data = input_serializer.validated_data
        shop = request.user.profile.shop
        phone = data.get('customer_phone', '')

        if data['payment_method'] == 'mpesa' and not phone:
            raise serializers.ValidationError({'customer_phone': 'Phone number is required for M-Pesa.'})

        with transaction.atomic():
            sale = Sale.objects.create(
                shop=shop,
                attendant=request.user,
                payment_method=data['payment_method'],
                customer_phone=phone,
            )
            total = Decimal('0')
            for line in data['items']:
                product = Product.objects.select_for_update().filter(shop=shop, id=line['product']).first()
                if product is None:
                    raise serializers.ValidationError({'items': 'A product in the cart was not found.'})
                if product.quantity < line['quantity']:
                    raise serializers.ValidationError(
                        {'items': f'Not enough stock for {product.name}. Only {product.quantity} left.'}
                    )
                SaleItem.objects.create(
                    sale=sale,
                    product=product,
                    quantity=line['quantity'],
                    unit_price=product.selling_price,
                    unit_cost=product.buying_price,
                )
                total += product.selling_price * line['quantity']
            sale.total_amount = total
            sale.save()
            if sale.payment_method == 'cash':
                complete_sale(sale)

        if sale.payment_method == 'mpesa':
            try:
                sale.checkout_request_id = start_payment(sale)
                sale.save()
            except MpesaError as exc:
                sale.status = 'failed'
                sale.save()
                return Response({'detail': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='simulate-payment')
    def simulate_payment(self, request, pk=None):
        sale = self.get_object()
        if not sale.checkout_request_id.startswith('SIMULATED'):
            return Response({'detail': 'Only simulated payments can be confirmed this way.'}, status=400)
        complete_sale(sale, receipt=f'SIM{sale.id:06d}')
        return Response(SaleSerializer(sale).data)


class MpesaCallbackView(APIView):
    # Safaricom calls this. It is not a logged-in user, so no authentication.
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            callback = request.data['Body']['stkCallback']
            checkout_id = callback['CheckoutRequestID']
            result_code = callback['ResultCode']
        except (KeyError, TypeError):
            return Response({'ResultCode': 1, 'ResultDesc': 'Bad data'}, status=400)

        sale = Sale.objects.filter(checkout_request_id=checkout_id).first()
        if sale and sale.status == 'pending':
            if result_code == 0:
                items = callback.get('CallbackMetadata', {}).get('Item', [])
                receipt = next(
                    (i.get('Value', '') for i in items if i.get('Name') == 'MpesaReceiptNumber'), ''
                )
                complete_sale(sale, str(receipt))
            else:
                sale.status = 'failed'
                sale.save()
        return Response({'ResultCode': 0, 'ResultDesc': 'Accepted'})


class AttendantListCreateView(generics.ListCreateAPIView):
    serializer_class = AttendantSerializer
    permission_classes = [IsOwner]

    def get_queryset(self):
        return User.objects.filter(
            profile__shop=self.request.user.profile.shop, profile__role='attendant'
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context['shop'] = self.request.user.profile.shop
        return context


class DashboardView(APIView):
    permission_classes = [IsOwner]

    def get(self, request):
        shop = request.user.profile.shop
        today = timezone.localdate()
        paid_sales = Sale.objects.filter(shop=shop, status='paid')
        today_sales = paid_sales.filter(created_at__date=today)

        today_total = today_sales.aggregate(total=Sum('total_amount'))['total'] or 0
        profit_expression = ExpressionWrapper(
            F('quantity') * (F('unit_price') - F('unit_cost')),
            output_field=DecimalField(max_digits=14, decimal_places=2),
        )
        today_profit = (
            SaleItem.objects.filter(sale__in=today_sales).aggregate(profit=Sum(profit_expression))['profit'] or 0
        )

        low_stock = Product.objects.filter(shop=shop, quantity__lte=F('low_stock_level'))

        chart = []
        for days_ago in range(6, -1, -1):
            day = today - timedelta(days=days_ago)
            total = paid_sales.filter(created_at__date=day).aggregate(total=Sum('total_amount'))['total'] or 0
            chart.append({'day': day.strftime('%a'), 'total': float(total)})

        recent = (
            Sale.objects.filter(shop=shop)
            .select_related('attendant')
            .prefetch_related('items__product')[:5]
        )
        context = {'request': request}
        return Response({
            'today_sales': float(today_total),
            'today_profit': float(today_profit),
            'low_stock_count': low_stock.count(),
            'low_stock_products': ProductSerializer(low_stock[:5], many=True, context=context).data,
            'chart': chart,
            'recent_sales': SaleSerializer(recent, many=True).data,
        })