from django.contrib.auth.models import User
from django.db import models


class Shop(models.Model):
    name = models.CharField(max_length=120)


    owner = models.OneToOneField(User, on_delete=models.CASCADE,
                             related_name='owned_shop')
    phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return self.name


class Profile(models.Model):
    ROLE_CHOICES = [('owner', 'Owner'), ('attendant', 'Attendant')]


    user = models.OneToOneField(User, on_delete=models.CASCADE,
                            related_name='profile')
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE,
                         related_name='members')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)


    def __str__(self):
        return f'{self.user.username} ({self.role})'


class Product(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE,
                             related_name='products')


    name = models.CharField(max_length=150)
    category = models.CharField(max_length=80, blank=True)
    buying_price = models.DecimalField(max_digits=10, decimal_places=2)
    selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=0)
    low_stock_level = models.PositiveIntegerField(default=5)
    created_at = models.DateTimeField(auto_now_add=True)


    class Meta:
        ordering = ['name']


    @property
    def is_low_stock(self):
        return self.quantity <= self.low_stock_level


    def __str__(self):
        return self.name


class Sale(models.Model):
    PAYMENT_CHOICES = [('cash', 'Cash'), ('mpesa', 'M-Pesa')]


    STATUS_CHOICES = [('pending', 'Pending'), ('paid', 'Paid'), ('failed',
                                                             'Failed')]
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE,
                         related_name='sales')
    attendant = models.ForeignKey(User, on_delete=models.PROTECT,
                              related_name='sales')
    total_amount = models.DecimalField(max_digits=12, decimal_places=2,
                                   default=0)
    payment_method = models.CharField(max_length=10, choices=PAYMENT_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES,
                          default='pending')
    customer_phone = models.CharField(max_length=20, blank=True)
    mpesa_receipt = models.CharField(max_length=30, blank=True)
    checkout_request_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


    class Meta:
        ordering = ['-created_at']


    def __str__(self):
        return f'Sale #{self.id} - {self.total_amount}'


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE,
                             related_name='items')


    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2)


    def __str__(self):
        return f'{self.product.name} x {self.quantity}'
