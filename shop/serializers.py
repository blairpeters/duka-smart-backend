from django.contrib.auth.models import User
from django.db import transaction
from rest_framework import serializers
from .models import Product, Profile, Sale, SaleItem, Shop


class RegisterSerializer(serializers.Serializer):


    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=6)
    shop_name = serializers.CharField(max_length=120)
    phone = serializers.CharField(max_length=20, required=False,allow_blank=True)


    def validate_username(self, value):


        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError('Username already taken.')
        return value


    @transaction.atomic
    def create(self, validated_data):


        user = User.objects.create_user(
            username=validated_data['username'],
            password=validated_data['password'],
        )
        shop = Shop.objects.create(
            name=validated_data['shop_name'],
            owner=user,
            phone=validated_data.get('phone', ''),
        )
        Profile.objects.create(user=user, shop=shop, role='owner')
        return user


class AttendantSerializer(serializers.ModelSerializer):


    password = serializers.CharField(write_only=True, min_length=6)


    class Meta:
        model = User
        fields = ['id', 'username', 'password']

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            password=validated_data['password'],
        )

        Profile.objects.create(user=user, shop=self.context['shop'],role='attendant')
        return user

class ProductSerializer(serializers.ModelSerializer):
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Product

        fields = [
            'id', 'name', 'category', 'buying_price', 'selling_price',
            'quantity', 'low_stock_level', 'is_low_stock',
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)

        request = self.context.get('request')
        # Attendants must not see what the shop paid for the goods
        if request and request.user.profile.role != 'owner':
            data.pop('buying_price', None)
        return data

class SaleItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name',read_only=True)

    class Meta:
        model = SaleItem

        fields = ['id', 'product', 'product_name', 'quantity', 'unit_price']

class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)

    attendant_name = serializers.CharField(source='attendant.username',read_only=True)

    class Meta:
        model = Sale

        fields = [
            'id', 'attendant_name', 'total_amount', 'payment_method',
            'status',
            'customer_phone', 'mpesa_receipt', 'checkout_request_id',
            'created_at', 'items',
        ]

class SaleItemInputSerializer(serializers.Serializer):
        product = serializers.IntegerField()

        quantity = serializers.IntegerField(min_value=1)

class SaleCreateSerializer(serializers.Serializer):
        items = SaleItemInputSerializer(many=True, allow_empty=False)

        payment_method = serializers.ChoiceField(choices=['cash', 'mpesa'])
        customer_phone = serializers.CharField(max_length=20, required=False,allow_blank=True)
