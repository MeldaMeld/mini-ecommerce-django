from django.db import models
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction

from .models import Product, Order, OrderItem


def product_list(request):
    q = request.GET.get('q', '').strip()
    in_stock = request.GET.get('in_stock') == '1'

    products = Product.objects.all()

    if q:
        products = products.filter(
            models.Q(title__icontains=q) | models.Q(description__icontains=q)
        )

    if in_stock:
        products = products.filter(stock__gt=0)

    return render(request, 'shop/product_list.html', {
        'products': products,
        'q': q,
        'in_stock': in_stock
    })


def _get_cart(session):
    cart = session.get('cart', {})
    session['cart'] = cart
    return cart


def cart_add(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    if product.stock <= 0:
        messages.error(request, "Bu ürün stokta yok.")
        return redirect('product_list')

    cart = _get_cart(request.session)
    pid = str(product_id)
    cart[pid] = cart.get(pid, 0) + 1
    request.session.modified = True

    messages.success(request, f"{product.title} sepete eklendi.")
    return redirect('product_list')


def cart_remove(request, product_id):
    cart = _get_cart(request.session)
    pid = str(product_id)
    if pid in cart:
        del cart[pid]
        request.session.modified = True
    return redirect('cart_detail')


def cart_detail(request):
    cart = _get_cart(request.session)

    items = []
    total = 0.0

    for pid, qty in cart.items():
        product = get_object_or_404(Product, id=int(pid))
        line_total = float(product.price) * qty
        total += line_total
        items.append({'product': product, 'qty': qty, 'line_total': line_total})

    return render(request, 'shop/cart_detail.html', {'items': items, 'total': total})


def checkout(request):
    cart = request.session.get('cart', {})
    if not cart:
        messages.error(request, "Sepet boş. Önce ürün ekle.")
        return redirect('product_list')

    if request.method == 'POST':
        address = request.POST.get('address', '').strip()
        if not address:
            messages.error(request, "Adres boş olamaz.")
            return redirect('checkout')

        try:
            with transaction.atomic():
                order = Order.objects.create(address=address, status='PAID')

                for pid, qty in cart.items():
                    product = get_object_or_404(Product, id=int(pid))

                    if product.stock < qty:
                        raise ValueError(f"Stok yetersiz: {product.title}")

                    product.stock -= qty
                    product.save()

                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        qty=qty,
                        price_at_purchase=product.price
                    )

        except ValueError as e:
            messages.error(request, str(e))
            return redirect('cart_detail')

        request.session['cart'] = {}
        request.session.modified = True

        messages.success(request, f"Sipariş oluşturuldu! Sipariş No: {order.id}")
        return redirect('order_detail', order_id=order.id)

    return render(request, 'shop/checkout.html')


def order_detail(request, order_id):
    order = get_object_or_404(Order, id=order_id)
    return render(request, 'shop/order_detail.html', {'order': order})


def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    return render(request, 'shop/product_detail.html', {'product': product})

def order_return(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    if order.status != 'DELIVERED':
        messages.error(request, "Sadece DELIVERED siparişler iade edilebilir.")
        return redirect('order_detail', order_id=order.id)

    with transaction.atomic():
        # stokları geri ekle
        for item in order.items.all():
            p = item.product
            p.stock += item.qty
            p.save()

        order.status = 'RETURNED'
        order.save()

    messages.success(request, "Sipariş iade edildi. Stok geri eklendi.")
    return redirect('order_detail', order_id=order.id)