from django.urls import path
from . import views

urlpatterns = [
    path('', views.product_list, name='product_list'),

    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/add/<int:product_id>/', views.cart_add, name='cart_add'),
    path('cart/remove/<int:product_id>/', views.cart_remove, name='cart_remove'),

    path('checkout/', views.checkout, name='checkout'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('product/<int:product_id>/', views.product_detail, name='product_detail'),
    path('orders/<int:order_id>/return/', views.order_return, name='order_return'),
]