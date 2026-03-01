from django.urls import path
from . import views

urlpatterns = [
    path('', views.product_list, name='product_list'),

    path('cart/', views.cart_detail, name='cart_detail'),

    path('cart/add/<int:product_id>/', views.cart_add, name='cart_add'),

    path('cart/remove/<int:product_id>/<str:size>/', views.cart_remove, name='cart_remove'),

    path('checkout/', views.checkout, name='checkout'),
    path('orders/<int:order_id>/', views.order_detail, name='order_detail'),
    path('product/<int:product_id>/', views.product_detail, name='product_detail'),
    path('orders/<int:order_id>/return/', views.order_return, name='order_return'),
    path('cart/inc/<int:product_id>/<str:size>/', views.cart_inc, name='cart_inc'),
    path('cart/dec/<int:product_id>/<str:size>/', views.cart_dec, name='cart_dec'),
    path('favorites/', views.favorites_list, name='favorites_list'),
    path('favorites/toggle/<int:product_id>/', views.favorite_toggle, name='favorite_toggle'),
]