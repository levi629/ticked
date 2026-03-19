import json
import random
import string

from django.http import JsonResponse
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt

from core.utils import send_response
from core.db import fetch_one, execute_query, execute_returning


def generate_transaction_id():
    return 'TX' + ''.join(random.choices(string.digits, k=10))


@csrf_exempt
def mock_pay(request):
    if request.method != 'POST':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse(send_response(4003, 'JSON алдаатай', []), status=400)

    booking_code = body.get('booking_code')
    customer_phone = body.get('customer_phone')
    method = body.get('method', 'MOCK')

    if not booking_code or not customer_phone:
        return JsonResponse(
            send_response(4002, 'booking_code болон customer_phone шаардлагатай', []),
            status=400
        )

    booking_sql = """
        SELECT
            booking_id,
            booking_code,
            customer_name,
            customer_phone,
            trip_id,
            total_amount,
            booking_status,
            created_at,
            expires_at
        FROM bookings
        WHERE booking_code = %s
          AND customer_phone = %s
    """
    booking = fetch_one(booking_sql, [booking_code, customer_phone])

    if not booking:
        return JsonResponse(send_response(4004, 'Захиалга олдсонгүй', []), status=404)

    if booking['booking_status'] == 'paid':
        return JsonResponse(send_response(4006, 'Энэ захиалга аль хэдийн төлөгдсөн байна', booking), status=409)

    if booking['booking_status'] == 'cancelled':
        return JsonResponse(send_response(4007, 'Цуцлагдсан захиалга төлөх боломжгүй', booking), status=409)

    expire_check_sql = """
        SELECT
            booking_id
        FROM bookings
        WHERE booking_id = %s
          AND booking_status = 'pending'
          AND expires_at > NOW()
    """
    valid_pending = fetch_one(expire_check_sql, [booking['booking_id']])

    if not valid_pending:
        return JsonResponse(
            send_response(4008, 'Захиалгын хугацаа дууссан байна. Дахин захиална уу.', []),
            status=409
        )

    tx_id = generate_transaction_id()

    insert_payment_sql = """
        INSERT INTO payments (
            booking_id,
            amount,
            method,
            status,
            transaction_id,
            paid_at
        )
        VALUES (%s, %s, %s, 'paid', %s, NOW())
        RETURNING payment_id, booking_id, amount, method, status, transaction_id, paid_at
    """

    update_booking_sql = """
        UPDATE bookings
        SET booking_status = 'paid'
        WHERE booking_id = %s
    """

    try:
        with transaction.atomic():
            payment = execute_returning(
                insert_payment_sql,
                [booking['booking_id'], booking['total_amount'], method, tx_id]
            )

            execute_query(update_booking_sql, [booking['booking_id']])

    except Exception as e:
        return JsonResponse(send_response(5000, f'Системийн алдаа: {str(e)}', []), status=500)

    updated_booking = fetch_one(booking_sql, [booking_code, customer_phone])

    return JsonResponse(send_response(2000, 'Төлбөр амжилттай', {
        'booking': updated_booking,
        'payment': payment
    }))