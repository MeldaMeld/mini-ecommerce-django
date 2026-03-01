from django.db import models
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction
from django.contrib.auth.decorators import login_required
from django.contrib.auth.decorators import login_required
from .models import Favorite

from .models import Product, Order, OrderItem, ProductSize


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

    fav_ids = set()
    if request.user.is_authenticated:
        fav_ids = set(Favorite.objects.filter(user=request.user).values_list("product_id", flat=True))

    return render(request, 'shop/product_list.html', {
        'products': products,
        'q': q,
        'in_stock': in_stock,
        'fav_ids': fav_ids,
    })


def _get_cart(session):
    cart = session.get('cart', {})
    session['cart'] = cart
    return cart


from .models import ProductSize

def cart_add(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    size = request.POST.get("size", "").strip()
    if not size:
        messages.error(request, "Lütfen beden seç.")
        return redirect("product_detail", product_id=product.id)

    ps = get_object_or_404(ProductSize, product=product, size=size)

    if ps.stock <= 0:
        messages.error(request, "Bu beden stokta yok.")
        return redirect("product_detail", product_id=product.id)

    cart = _get_cart(request.session)
    key = f"{product_id}|{size}"
    cart[key] = cart.get(key, 0) + 1
    request.session.modified = True

    messages.success(request, f"{product.title} ({size}) sepete eklendi.")
    return redirect("product_list")


def cart_remove(request, product_id, size):
    cart = _get_cart(request.session)
    key = f"{product_id}|{size}"
    if key in cart:
        del cart[key]
        request.session.modified = True
    return redirect('cart_detail')

def cart_inc(request, product_id, size):
    cart = _get_cart(request.session)
    key = f"{product_id}|{size}"

    # 🔥 İlgili beden kaydını bul
    ps = get_object_or_404(ProductSize, product_id=product_id, size=size)

    current_qty = int(cart.get(key, 0))

    # 🔴 Stok kontrolü burada
    if current_qty >= ps.stock:
        messages.error(request, "Bu beden için stok sınırına ulaşıldı.")
        return redirect("cart_detail")

    cart[key] = current_qty + 1
    request.session.modified = True

    return redirect("cart_detail")


def cart_dec(request, product_id, size):
    cart = _get_cart(request.session)
    key = f"{product_id}|{size}"

    if key in cart:
        new_qty = int(cart[key]) - 1
        if new_qty <= 0:
            del cart[key]
        else:
            cart[key] = new_qty

        request.session.modified = True

    return redirect("cart_detail")


def cart_detail(request):
    cart = _get_cart(request.session)

    items = []
    subtotal = Decimal("0.00")

    for key, qty in cart.items():
        pid, size = key.split("|")         
        product = get_object_or_404(Product, id=int(pid))
        qty = int(qty)

        line_total = (Decimal(str(product.price)) * qty).quantize(Decimal("0.01"))
        subtotal += line_total
        items.append({
            "product": product,
            "size": size,
            "qty": qty,
            "line_total": line_total
})

    d_first = first_order_discount(request.user, subtotal)
    discount_total = d_first
    grand_total = (subtotal - discount_total).quantize(Decimal("0.01"))

    return render(request, 'shop/cart_detail.html', {
        'items': items,
        'subtotal': subtotal,
        'd_first': d_first,
        'discount_total': discount_total,
        'grand_total': grand_total,
        'total': grand_total,  # eski template bozulmasın diye
    })

from django.contrib.auth.decorators import login_required

@login_required
def checkout(request):
    cart = _get_cart(request.session)
    if not cart:
        messages.error(request, "Sepet boş. Önce ürün ekle.")
        return redirect('product_list')

    # Sepeti hesapla (özet göstermek için)
    items = []
    subtotal = Decimal("0.00")

    for key, qty in cart.items():
        pid, size = key.split("|")  # "9|M"
        product = get_object_or_404(Product, id=int(pid))
        qty = int(qty)

        line_total = (Decimal(str(product.price)) * qty).quantize(Decimal("0.01"))
        subtotal += line_total

        items.append({
            "product": product,
            "size": size,           
            "qty": qty,
            "line_total": line_total
        })

    d_first = first_order_discount(request.user, subtotal)
    grand_total = (subtotal - d_first).quantize(Decimal("0.01"))

    if request.method == 'POST':
        address = request.POST.get('address', '').strip()

        # demo kart alanları
        card_name = request.POST.get("card_name", "").strip()
        card_number = request.POST.get("card_number", "").strip()
        exp = request.POST.get("exp", "").strip()
        cvv = request.POST.get("cvv", "").strip()

        if not address:
            messages.error(request, "Adres boş olamaz.")
            return render(request, 'shop/checkout.html', {
                "items": items,
                "subtotal": subtotal,
                "d_first": d_first,
                "grand_total": grand_total,
            })

        # gerçek ödeme yok ama boş bırakılmasın
        if not (card_name and card_number and exp and cvv):
            messages.error(request, "Kart bilgilerini eksiksiz gir.")
            return render(request, 'shop/checkout.html', {
                "items": items,
                "subtotal": subtotal,
                "d_first": d_first,
                "grand_total": grand_total,
            })

        try:
            with transaction.atomic():
                order = Order.objects.create(
                    user=request.user,
                    address=address,
                    status='PAID'
                )

            for it in items:
                product = it["product"]
                size = it["size"]
                qty = it["qty"]

                ps = get_object_or_404(ProductSize, product=product, size=size)

                if ps.stock < qty:
                    raise ValueError(f"Stok yetersiz: {product.title} ({size})")

                ps.stock -= qty
                ps.save()

                OrderItem.objects.create(
                    order=order,
                    product=product,
                    qty=qty,
                    price_at_purchase=product.price,
                    size=size
                )

        except ValueError as e:
            messages.error(request, str(e))
            return redirect('cart_detail')

        # sepeti temizle
        request.session['cart'] = {}
        request.session.modified = True

        messages.success(request, f"Ödeme alındı ✅ Sipariş oluşturuldu! No: {order.id}")
        return redirect('order_detail', order_id=order.id)

    # GET: ödeme ekranını göster
    return render(request, 'shop/checkout.html', {
        "items": items,
        "subtotal": subtotal,
        "d_first": d_first,
        "grand_total": grand_total,
    })

def order_detail(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    # güvenlik (sipariş başkasınınsa gösterme) - istersen kalsın
    if order.user and request.user.is_authenticated and order.user != request.user and not request.user.is_staff:
        return redirect('product_list')

    items = order.items.all()  # related_name'in "items" olduğunu varsayıyorum (sende return kısmında order.items.all() vardı)

    subtotal = Decimal("0.00")
    for it in items:
        line_total = (Decimal(str(it.price_at_purchase)) * int(it.qty)).quantize(Decimal("0.01"))
        subtotal += line_total

    d_first = Decimal("0.00")
    # Bu sipariş kullanıcının ilk siparişi ise gösterelim:
    if order.user:
        # Bu siparişten önce aynı kullanıcıya ait hiç sipariş yoksa "ilk sipariş" say
        has_prev = Order.objects.filter(user=order.user, id__lt=order.id).exists()
        if not has_prev:
            d_first = (subtotal * Decimal("0.10")).quantize(Decimal("0.01"))

    grand_total = (subtotal - d_first).quantize(Decimal("0.01"))

    return render(request, 'shop/order_detail.html', {
        'order': order,
        'items': items,
        'subtotal': subtotal,
        'd_first': d_first,
        'grand_total': grand_total,
    })

def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    return render(request, 'shop/product_detail.html', {'product': product})

def order_return(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    # ✅ İade/iptal edilebilecek statüler
    allowed = {"DELIVERED", "CANCELED"}

    if order.status not in allowed:
        messages.error(request, "Bu sipariş bu durumda iade/iptal edilemez.")
        return redirect('order_detail', order_id=order.id)

    # ✅ Zaten RETURNED ise tekrar stok ekleme
    if order.status == "RETURNED":
        messages.info(request, "Bu sipariş zaten iade edilmiş.")
        return redirect('order_detail', order_id=order.id)

    with transaction.atomic():
        # stokları geri ekle (beden bazlı)
        for item in order.items.all():
            if item.size:
                ps = get_object_or_404(ProductSize, product=item.product, size=item.size)
                ps.stock += item.qty
                ps.save()
            else:
                # Eski siparişlerde beden yoksa dokunma (istersen product.stock'a ekleyebilirsin)
                pass

        # statüyü RETURNED'e çek
        order.status = 'RETURNED'
        order.save()

    messages.success(request, "Sipariş iade/iptal edildi. Stok geri eklendi.")
    return redirect('order_detail', order_id=order.id)

def first_order_discount(user, subtotal: Decimal) -> Decimal:
    """İlk siparişe %10 (sadece login kullanıcı)"""
    if not user.is_authenticated:
        return Decimal("0.00")
    # kullanıcının hiç PAID/SHIPPED/DELIVERED siparişi yoksa ilk sipariş kabul edelim
    has_order = Order.objects.filter(user=user).exclude(status="CREATED").exists()
    if has_order:
        return Decimal("0.00")
    return (subtotal * Decimal("0.10")).quantize(Decimal("0.01"))


@login_required
def favorite_toggle(request, product_id):
    product = get_object_or_404(Product, id=product_id)

    fav = Favorite.objects.filter(user=request.user, product=product).first()
    if fav:
        fav.delete()
        messages.info(request, f"Favorilerden çıkarıldı: {product.title}")
    else:
        Favorite.objects.create(user=request.user, product=product)
        messages.success(request, f"Favorilere eklendi: {product.title}")

    # geldiği sayfaya dönsün
    return redirect(request.META.get("HTTP_REFERER", "product_list"))


@login_required
def favorites_list(request):
    fav_products = Product.objects.filter(favorited_by__user=request.user).order_by("-favorited_by__created_at")
    return render(request, "shop/favorites_list.html", {"products": fav_products})