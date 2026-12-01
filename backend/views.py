from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.db import transaction
from django.conf import settings
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework import viewsets, status
from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
import requests
import yaml
from backend.filters import ProductInfoFilter
from backend.models import *
from backend.serializers import ShopSerializer, ObtainTokenPairSerializer, RegistrationSerializer, \
    ProductInfoSerializer, OrderSerializer, ContactSerializer
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes, force_str
import uuid


class PartnerUpdate(APIView):
    """
    Класс для обновления прайса от поставщика
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.type != 'shop':
            return Response({'Status': False, 'Error': 'Только для магазинов'}, status=403)

        url = request.data.get('url')
        if not url:
            return Response({'Status': False, 'Error': 'Не указан url'}, status=400)

        try:
            URLValidator()(url)
        except ValidationError:
            return Response({'Status': False, 'Error': 'Некорректный url'}, status=400)

        try:
            response = requests.get(url)
            data = yaml.safe_load(response.content)
        except Exception as e:
            return Response({'Status': False, 'Error': f'Ошибка загрузки файла: {e}'}, status=400)

        shop, _ = Shop.objects.get_or_create(
            name=data['shop'],
            defaults={'url': url, 'state': True}
        )

        if not request.user.shop:
            request.user.shop = shop
            request.user.save()

        ProductInfo.objects.filter(shop=shop).delete()

        for cat in data.get('categories', []):
            category, _ = Category.objects.get_or_create(
                id=cat['id'],
                defaults={'name': cat['name']}
            )
            category.shops.add(shop)

        for good in data.get('goods', []):
            product, _ = Product.objects.get_or_create(
                name=good['name'],
                defaults={
                    'category_id': good['category'],
                    'model': good.get('model', ''),
                    'description': ''
                }
            )

            product_info = ProductInfo.objects.create(
                product=product,
                shop=shop,
                quantity=good['quantity'],
                price=good['price'],
                price_rrc=good['price_rrc']
            )

            for name, value in good.get('parameters', {}).items():
                parameter, _ = Parameter.objects.get_or_create(name=name)
                ProductParameter.objects.create(
                    product_info=product_info,
                    parameter=parameter,
                    value=str(value)
                )

        return Response({'Status': True, 'Message': 'Прайс успешно загружен'})


class RegistrationView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        if serializer.is_valid():
            user=serializer.save()
            token = ConfirmEmailToken.objects.create(user=user)

            message = (
                f'Для подтверждения аккаунта отправьте POST-запрос на /api/v1/user/confirm/\n'
                f'email: {user.email}\n'
                f'token: {token.key}\n\n'
            )

            send_mail(
                subject='Подтверждение регистрации',
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )

            return Response({
                'Status': True,
                'Message': 'Пользователь успешно зарегестрирован. Проверьте email для подтверждения',
                'user_id': user.id,
                'email': user.email
            }, status=status.HTTP_201_CREATED)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

class ObtainTokenPairView(TokenObtainPairView):
    serializer_class = ObtainTokenPairSerializer

class ShopViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Shop.objects.filter(state=True)
    serializer_class = ShopSerializer
    permission_classes = [AllowAny]

class ProductInfoViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ProductInfo.objects.all()
    serializer_class = ProductInfoSerializer
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend]
    filterset_class = ProductInfoFilter

    def get_queryset(self):
        return ProductInfo.objects.select_related(
            'product', 'shop', 'product__category'
        ).prefetch_related(
            'product_parameters__parameter'
        ).filter(shop__state=True, quantity__gt=0)

class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related(
            'order_items__product_info__product',
            'order_items__product_info__shop'
        )

    def get_basket(self):
        basket, created = Order.objects.get_or_create(
            user=self.request.user,
            status='basket'
        )
        return basket

    @action(detail=False, methods=['get'])
    def basket(self, request):
        basket = self.get_basket()
        serializer = self.get_serializer(basket)
        return Response(serializer.data)

    @action(detail=False, methods=['post'])
    def basket_add(self, request):
        product_info_id = request.data.get('product_info_id')
        quantity = int(request.data.get('quantity', 1))

        if not product_info_id:
            return Response({'error': 'Необходим product_info_id'}, status=400)
        try:
            product_info = ProductInfo.objects.get(
                id = product_info_id,
                shop__state = True,
                quantity__gte = quantity
            )
        except ProductInfo.DoesNotExist:
            return Response({'error': 'Товар не найден'}, status=400)

        basket = self.get_basket()

        order_item, created = OrderItem.objects.get_or_create(
            order = basket,
            product_info = product_info,
            defaults = {'quantity': quantity}
        )

        if not created:
            order_item.quantity += quantity
            order_item.save()
        return Response({'Status': True, 'message': 'Товар добавлен в корзину'})

    @action(detail=False, methods=['post'])
    def basket_delete(self, request):
        order_item_id = request.data.get('order_item_id')

        if not order_item_id:
            return Response({'error': 'Необходим order_item_id'}, status=400)

        deleted, _ = OrderItem.objects.filter(
            id = order_item_id,
            order__user = request.user,
            order__status = 'basket'
        ).delete()

        if deleted:
            return Response({'Status': True, 'message': 'Товар удалён из корзины'})
        return Response({'error': 'Товар не найден'}, status=404)

    @action(detail=False, methods=['post'])
    def confirm_order(self, request):
        contact_id = request.data.get('contact_id')
        if not contact_id:
            return Response({'error': 'Необходим contact_id'}, status=400)
        try:
            basket = Order.objects.get(user=request.user, status='basket')
        except Order.DoesNotExist:
            return Response({'error': 'Корзина пуста'}, status=400)
        if not basket.order_items.exists():
            return Response({'error': 'Корзина пуста'}, status=400)
        try:
            contact = Contact.objects.get(id=contact_id, user=request.user)
        except Contact.DoesNotExist:
            return Response({'error': 'Контакт не найден'}, status=400)
        try:
            with transaction.atomic():
                basket.contact = contact
                basket.status = 'new'
                basket.save()

                for item in basket.order_items.all():
                    product_info = item.product_info
                    if product_info.quantity < item.quantity:
                        raise ValueError(f'Недостаточное количество товара: {product_info.product.name}')
                    product_info.quantity -= item.quantity
                    product_info.save()

                subject_client = f'Заказ №{basket.id} подтверждён'
                message_client = (
                    f'Заказ №{basket.id} успешно оформлен.\n'
                    f'Сумма заказа: {basket.total_sum} руб.\n'
                    f'Статус: Новый заказ\n\n'
                )
                send_mail(
                    subject_client,
                    message_client,
                    settings.DEFAULT_FROM_EMAIL,
                    [request.user.email],
                    fail_silently=False,
                )

                subject_admin = f'Новый заказ №{basket.id}'
                message_admin = (
                    f'Оформлен новый заказ №{basket.id}\n'
                    f'Покупатель: {request.user.email}\n'
                    f'Сумма: {basket.total_sum} руб.\n'
                    f'Контакт: {contact.last_name} {contact.first_name}, тел. {contact.phone}'
                )
                send_mail(
                    subject_admin,
                    message_admin,
                    settings.DEFAULT_FROM_EMAIL,
                    [settings.ADMIN_EMAIL],
                    fail_silently=False,
                )

        except ValueError as e:
            return Response({'Status': False, 'Error': str(e)}, status=400)
        except Exception as e:
            return Response({'Status': False, 'Error': f'Ошибка при подтверждении: {e}'}, status=500)

        return Response({
            'Status': True,
            'Message': 'Заказ успешно подтверждён',
            'order_id': basket.id
        })


class ContactViewSet(viewsets.ModelViewSet):
    queryset = Contact.objects.all()
    serializer_class = ContactSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Contact.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

class ConfirmAccount(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        token_key = request.data.get('token')

        if not email or not token_key:
            return Response({'Status': False, 'Error': 'Необходимы email и token'}, status = status.HTTP_400_BAD_REQUEST)
        try:
            user = User.objects.get(email=email)
            token = ConfirmEmailToken.objects.get(user=user, key = token_key)
        except (User.DoesNotExist, ConfirmEmailToken.DoesNotExist):
            return Response({'Status': False, 'Error': 'Неверный email или токен'}, status=status.HTTP_400_BAD_REQUEST)

        user.is_active = True
        user.save()
        token.delete()

        return Response({'Status': True, 'Message': 'Аккаунт успешно подтверждён'})

class PartnerState(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.type != 'shop':
            return Response({'Status': False, 'Error': 'Только для магазинов'}, status=403)

        shop = request.user.shop
        if not shop:
            return Response({'Status': False, 'Error': 'Магазин не привязан'}, status=400)
        return Response({'Status': True, 'state': shop.state})

    def post(self, request):
        if request.user.type != 'shop':
            return Response({'Status': False, 'Error': 'Только для магазинов'}, status=403)

        shop = request.user.shop
        if not shop:
            return Response({'Status': False, 'Error': 'Магазин не привязан'}, status=400)

        state = request.data.get('state')
        if state is None:
            return Response({'Status': False, 'Error': 'Необходим параметр state'}, status=400)

        shop.state = bool(state)
        shop.save()

        return Response({'Status': True, 'state': shop.state})


class PartnerOrders(APIView):
    permission_classes=[IsAuthenticated]

    def get(self, request):
        if request.user.type != 'shop':
            return Response({'Status': False, 'Error': 'Только для магазинов'}, status=403)

        shop = request.user.shop
        if not shop:
            return Response({'Status': False, 'Error': 'Магазин не привязан'}, status=400)

        orders = Order.objects.filter(
            order_items__product_info__shop=shop
        ).exclude(
            status='basket'
        ).distinct().prefetch_related(
            'order_items__product_info__product',
            'order_items__product_info__shop',
            'contact'
        ).order_by('-dt')

        serializer = OrderSerializer(orders, many=True)
        return Response(serializer.data)

class PasswordResetRequest(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email')
        if not email:
            return Response({'Status': False, 'Error': 'Необходим email'}, status=400)
        try:
            user=User.objects.get(email=email)
        except User.DoesNotExist:
            # Не сообщаем в ответе, что email существует (безопасность)
            return Response({'Status': True, 'Message': 'Письмо отправлено на email'})

        token_generator = PasswordResetTokenGenerator()
        token = token_generator.make_token(user)
        uid = urlsafe_base64_encode(force_bytes(user.pk))

        message = (
            f'Используйте следующие данные для смены пароля:\n'
            f'uid: {uid}\n'
            f'token: {token}\n\n'
        )

        send_mail(
            subject='Сброс пароля',
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )

        return Response({
            'Status': True,
            'Message': 'Письмо отправлено на email'
        })

class PasswordResetConfirm(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        uid = request.data.get('uid')
        token = request.data.get('token')
        password = request.data.get('password')

        if not all([uid, token, password]):
            return Response({'Status': False, 'Error': 'Необходимы uid, token и password'},status=400)
        try:
            user_id = force_str(urlsafe_base64_decode(uid))
            user = User.objects.get(pk=user_id)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return Response({'Status': False, 'Error': 'Неверный uid'}, status=400)

        token_generator = PasswordResetTokenGenerator()
        if not token_generator.check_token(user, token):
            return Response({'Status': False, 'Error': 'Неверный или устаревший токен'}, status=400)

        user.set_password(password)
        user.save()

        return Response({'Status': True, 'Message': 'Пароль успешно изменён'})