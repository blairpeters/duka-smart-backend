from django.contrib import admin
from .models import Product, Profile, Sale, SaleItem, Shop


class SaleItemInline(admin.TabularInline):


    model = SaleItem
    extra = 0


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):


    list_display = ('id', 'shop', 'attendant', 'total_amount',
                    'payment_method', 'status', 'created_at')
    list_filter = ('status', 'payment_method')
    inlines = [SaleItemInline]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):


    list_display = ('name', 'shop', 'buying_price', 'selling_price',
                    'quantity')

    search_fields = ('name',)
admin.site.register(Shop)
admin.site.register(Profile)
