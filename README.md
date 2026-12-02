# API-сервис заказа товаров для розничных сетей

Backend-приложение на Django REST Framework для автоматизации закупок в розничной сети.

## Описание

Сервис позволяет покупателям заказывать товары из каталога нескольких поставщиков, а поставщикам — загружать прайс, управлять приёмом заказов и просматривать заказы по своим товарам.

### Роли пользователей

**Покупатель (buyer):**
- регистрация, подтверждение email, авторизация (JWT);
- просмотр каталога с фильтрами и поиском;
- работа с корзиной (добавление / удаление товаров от разных магазинов);
- управление контактами (адресами доставки);
- оформление заказа;
- получение email-подтверждения заказа;
- просмотр своих заказов;
- сброс пароля.

**Поставщик (shop):**
- загрузка/обновление прайса по URL (YAML);
- включение/отключение приёма заказов;
- просмотр заказов, содержащих товары своего магазина.

## Стек

- Python 3.10+
- Django 6.1
- Django REST Framework
- djangorestframework-simplejwt
- django-filter
- PostgreSQL
- PyYAML, requests

## Установка и запуск

### 1. Клонирование и окружение

```bash
git clone https://github.com/M-Alex96/pd_146_diploma
cd pd_146_diploma
python -m venv venv
source venv/bin/activate (Linux/macOS)
или venv\Scripts\activate (Windows)
pip install -r requirements.txt
```

### 2. База данных PostgreSQL

Создайте БД и пользователя (пример):

```sql
CREATE USER netology WITH PASSWORD 'netology';
CREATE DATABASE netology_diploma_project OWNER netology;
```

Параметры подключения заданы в `settings.py`:

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'netology_diploma_project',
        'HOST': '127.0.0.1',
        'PORT': '5432',
        'USER': 'netology',
        'PASSWORD': 'netology',
    }
}
```

### 3. Миграции и суперпользователь

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
```

### 4. Загрузка тестовых данных (опционально)

Есть fixture в формате Django dump:

```bash
python manage.py loaddata shop1.json
```

Либо загрузить прайс через API поставщика (см. раздел Partner).

### 5. Запуск сервера

```bash
python manage.py runserver
```

API доступен по адресу: `http://127.0.0.1:8000/api/v1/`  
Админ панель: `http://127.0.0.1:8000/admin/`

Письма в режиме разработки выводятся в консоль (`EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'`).

---

## API Endpoints

Префикс: `/api/v1/`

### Аутентификация и пользователь

| Метод | URL | Описание | Auth |
|-------|-----|----------|------|
| POST | `/registration/` | Регистрация | — |
| POST | `/user/confirm/` | Подтверждение email (email + token) | — |
| POST | `/login/` | Получение JWT (email + password) | — |
| POST | `/refresh/` | Обновление access-токена | — |
| POST | `/user/password_reset/` | Запрос сброса пароля | — |
| POST | `/user/password_reset/confirm/` | Подтверждение сброса (uid, token, password) | — |

**Регистрация (пример):**
```json
{
  "last_name": "Trump",
  "first_name": "Donald",
  "email": "whitehouse@gmail.com",
  "password": "MAGA6767",
  "type": "buyer"
}
```
После регистрации на email приходит письмо с токеном. Подтверждение:
```json
{
  "email": "whitehouse@gmail.com",
  "token": "<ключ из письма>"
}
```

**Логин:**
```json
{
  "email": "whitehouse@gmail.com",
  "password": "MAGA6767"
}
```
В ответе — `access` и `refresh`. Дальше в заголовке:  
`Authorization: Bearer <access>`

### Каталог

| Метод | URL | Описание | Auth |
|-------|-----|----------|------|
| GET | `/shops/` | Список активных магазинов | — |
| GET | `/products/` | Список товаров (ProductInfo) | — |
| GET | `/products/{id}/` | Детали товара | — |

Фильтры для `/products/`:
- `shop` — id магазина
- `category` — id категории
- `search` — поиск по названию/модели

Пример: `/api/v1/products/?shop=1&category=224&search=iphone`

### Корзина и заказы

| Метод | URL | Описание | Auth |
|-------|-----|----------|------|
| GET | `/orders/basket/` | Текущая корзина | JWT |
| POST | `/orders/basket_add/` | Добавить товар | JWT |
| POST | `/orders/basket_delete/` | Удалить позицию | JWT |
| POST | `/orders/confirm_order/` | Подтвердить заказ | JWT |
| GET | `/orders/` | Список заказов пользователя | JWT |
| GET | `/orders/{id}/` | Детали заказа | JWT |

**Добавление в корзину:**
```json
{
  "product_info_id": 1,
  "quantity": 2
}
```

**Подтверждение заказа:**
```json
{
  "contact_id": 1
}
```
При успехе статус корзины меняется на `new`, количество на складе уменьшается, клиенту и администратору уходят письма.

### Контакты

| Метод | URL | Описание | Auth |
|-------|-----|----------|------|
| GET | `/contacts/` | Список контактов | JWT |
| POST | `/contacts/` | Создать контакт | JWT |
| GET/PUT/PATCH/DELETE | `/contacts/{id}/` | Работа с контактом | JWT |

**Пример контакта:**
```json
{
  "last_name": "Trump",
  "first_name": "Donald",
  "middle_name": "John",
  "email": "whitehouse@example.com",
  "phone": "+79001234567",
  "city": "New York",
  "street": "5th Ave",
  "house": "725",
  "apartment": "1"
}
```

### Партнёр (поставщик)

Только для пользователей с `type=shop`.

| Метод | URL | Описание | Auth |
|-------|-----|----------|------|
| POST | `/partner/update` | Загрузка прайса по URL | JWT (shop) |
| GET | `/partner/state` | Текущий статус приёма заказов | JWT (shop) |
| POST | `/partner/state` | Включить/выключить приём заказов | JWT (shop) |
| GET | `/partner/orders` | Заказы с товарами магазина | JWT (shop) |

**Обновление прайса:**
```json
{
  "url": "https://example.com/shop1.yaml"
}
```

**Смена состояния:**
```json
{
  "state": true
}
```

Формат YAML прайса:
```yaml
shop: Название магазина
categories:
  - id: 224
    name: Смартфоны
goods:
  - id: 4216292
    category: 224
    model: apple/iphone/xs-max
    name: Смартфон Apple iPhone XS Max 512GB
    price: 110000
    price_rrc: 116990
    quantity: 14
    parameters:
      "Диагональ (дюйм)": 6.5
      "Цвет": золотистый
```

---

## Модели данных

- **Shop** — магазин (название, url, state)
- **Category** — категория (m2m с магазинами)
- **Product** — товар (название, модель, описание, категория)
- **ProductInfo** — цена/наличие товара в конкретном магазине
- **Parameter / ProductParameter** — характеристики товара
- **User** — кастомный пользователь (email как логин, type: buyer/shop)
- **Contact** — контакты/адреса доставки
- **Order / OrderItem** — заказ и позиции (статусы: basket, new, confirmed, assembled, sent, delivered, canceled)
- **ConfirmEmailToken** — токен подтверждения регистрации

---

## Типовой сценарий

1. Регистрация покупателя → письмо с токеном → `POST /user/confirm/`.
2. Логин → получение JWT.
3. Просмотр каталога: `GET /products/?search=...`.
4. Добавление товаров в корзину: `POST /orders/basket_add/`.
5. Создание контакта: `POST /contacts/`.
6. Подтверждение заказа: `POST /orders/confirm_order/` с `contact_id`.
7. Проверка писем в консоли и списка заказов: `GET /orders/`.

Для поставщика:
1. Регистрация с `"type": "shop"` (или создание через админку).
2. `POST /partner/update` с URL YAML-файла.
3. При необходимости `POST /partner/state`.
4. Просмотр заказов: `GET /partner/orders`.

---
