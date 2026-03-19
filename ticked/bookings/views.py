import json
import random
import string

from django.http import JsonResponse
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt

from core.utils import send_response
from core.db import fetch_one, fetch_all, execute_returning, execute_query


def generate_booking_code():
    return 'BK' + ''.join(random.choices(string.digits, k=6))


@csrf_exempt
def hold_booking(request):
    if request.method != 'POST':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse(send_response(4003, 'JSON алдаатай', []), status=400)

    trip_id = body.get('trip_id')
    customer_name = body.get('customer_name')
    customer_phone = body.get('customer_phone')
    seat_numbers = body.get('seat_numbers')

    if not trip_id or not customer_name or not customer_phone or not seat_numbers:
        return JsonResponse(
            send_response(4002, 'trip_id, customer_name, customer_phone, seat_numbers шаардлагатай', []),
            status=400
        )

    if not isinstance(seat_numbers, list) or len(seat_numbers) == 0:
        return JsonResponse(send_response(4002, 'seat_numbers массив байх ёстой', []), status=400)

    trip_sql = """
        SELECT
            t.trip_id,
            t.base_price,
            t.bus_id,
            b.seat_count
        FROM trips t
        JOIN buses b ON b.bus_id = t.bus_id
        WHERE t.trip_id = %s
          AND t.status = 'active'
    """
    trip = fetch_one(trip_sql, [trip_id])

    if not trip:
        return JsonResponse(send_response(4004, 'Trip олдсонгүй', []), status=404)

    for seat in seat_numbers:
        if not isinstance(seat, int):
            return JsonResponse(send_response(4002, 'seat_numbers дотор зөвхөн integer байна', []), status=400)
        if seat < 1 or seat > trip['seat_count']:
            return JsonResponse(
                send_response(4002, f'{seat} суудал энэ автобусанд байхгүй', []),
                status=400
            )

    placeholders = ','.join(['%s'] * len(seat_numbers))

    occupied_sql = f"""
        SELECT bp.seat_number
        FROM booking_passengers bp
        JOIN bookings b ON b.booking_id = bp.booking_id
        WHERE b.trip_id = %s
          AND bp.seat_number IN ({placeholders})
          AND b.booking_status IN ('pending', 'paid')
          AND (
              b.booking_status = 'paid'
              OR b.expires_at > NOW()
          )
    """
    occupied = fetch_all(occupied_sql, [trip_id] + seat_numbers)

    if occupied:
        return JsonResponse(
            send_response(4005, 'Зарим суудал аль хэдийн захиалагдсан байна', occupied),
            status=409
        )

    total_amount = float(trip['base_price']) * len(seat_numbers)
    booking_code = generate_booking_code()

    insert_booking_sql = """
        INSERT INTO bookings (
            booking_code,
            customer_phone,
            customer_name,
            trip_id,
            total_amount,
            booking_status,
            expires_at
        )
        VALUES (%s, %s, %s, %s, %s, 'pending', NOW() + INTERVAL '10 minutes')
        RETURNING booking_id, booking_code, customer_phone, customer_name, trip_id, total_amount,
                  booking_status, created_at, expires_at
    """

    try:
        with transaction.atomic():
            booking = execute_returning(
                insert_booking_sql,
                [booking_code, customer_phone, customer_name, trip_id, total_amount]
            )

            passenger_sql = """
                INSERT INTO booking_passengers (
                    booking_id,
                    passenger_name,
                    passenger_phone,
                    seat_number,
                    fare
                )
                VALUES (%s, %s, %s, %s, %s)
            """

            for seat in seat_numbers:
                execute_query(
                    passenger_sql,
                    [booking['booking_id'], customer_name, customer_phone, seat, trip['base_price']]
                )

    except Exception as e:
        return JsonResponse(send_response(5000, f'Системийн алдаа: {str(e)}', []), status=500)

    return JsonResponse(send_response(2000, 'Амжилттай', {
        "booking": booking,
        "seat_numbers": seat_numbers
    }))


@csrf_exempt
def lookup_booking(request):
    if request.method != 'POST':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse(send_response(4003, 'JSON алдаатай', []), status=400)

    booking_code = body.get('booking_code')
    phone = body.get('customer_phone')

    if not booking_code or not phone:
        return JsonResponse(
            send_response(4002, 'booking_code болон customer_phone шаардлагатай', []),
            status=400
        )

    sql = """
        SELECT
            b.booking_id,
            b.booking_code,
            b.customer_name,
            b.customer_phone,
            b.trip_id,
            b.total_amount,
            b.booking_status,
            b.created_at,
            b.expires_at
        FROM bookings b
        WHERE b.booking_code = %s
          AND b.customer_phone = %s
    """
    booking = fetch_one(sql, [booking_code, phone])

    if not booking:
        return JsonResponse(send_response(4004, 'Захиалга олдсонгүй', []), status=404)

    return JsonResponse(send_response(2000, 'Амжилттай', booking))


def booking_detail(request, booking_code):
    if request.method != 'GET':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    phone = request.GET.get('phone')
    if not phone:
        return JsonResponse(send_response(4002, 'phone шаардлагатай', []), status=400)

    booking_sql = """
        SELECT
            b.booking_id,
            b.booking_code,
            b.customer_name,
            b.customer_phone,
            b.trip_id,
            b.total_amount,
            b.booking_status,
            b.created_at,
            b.expires_at,

            t.departure_time,
            t.arrival_time,
            t.base_price,

            dc.city_name AS departure_city,
            ac.city_name AS arrival_city,
            ds.station_name AS departure_station,
            ast.station_name AS arrival_station,

            o.operator_name,
            bus.bus_type,
            bus.plate_number
        FROM bookings b
        JOIN trips t ON t.trip_id = b.trip_id
        JOIN routes r ON r.route_id = t.route_id
        JOIN cities dc ON dc.city_id = r.departure_city_id
        JOIN cities ac ON ac.city_id = r.arrival_city_id
        JOIN stations ds ON ds.station_id = t.departure_station_id
        JOIN stations ast ON ast.station_id = t.arrival_station_id
        JOIN operators o ON o.operator_id = t.operator_id
        JOIN buses bus ON bus.bus_id = t.bus_id
        WHERE b.booking_code = %s
          AND b.customer_phone = %s
    """
    booking = fetch_one(booking_sql, [booking_code, phone])

    if not booking:
        return JsonResponse(send_response(4004, 'Захиалга олдсонгүй', []), status=404)

    passengers_sql = """
        SELECT
            bp.bp_id,
            bp.passenger_name,
            bp.passenger_phone,
            bp.seat_number,
            bp.fare
        FROM booking_passengers bp
        JOIN bookings b ON b.booking_id = bp.booking_id
        WHERE b.booking_code = %s
          AND b.customer_phone = %s
        ORDER BY bp.seat_number
    """
    passengers = fetch_all(passengers_sql, [booking_code, phone])

    payment_sql = """
        SELECT
            payment_id,
            amount,
            method,
            status,
            transaction_id,
            paid_at
        FROM payments
        WHERE booking_id = %s
        ORDER BY payment_id DESC
    """
    payments = fetch_all(payment_sql, [booking['booking_id']])

    return JsonResponse(send_response(2000, 'Амжилттай', {
        "booking": booking,
        "passengers": passengers,
        "payments": payments
    }))

@csrf_exempt
def expire_cleanup(request):
    if request.method != 'POST':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    expired_list_sql = """
        SELECT
            booking_id,
            booking_code,
            customer_phone,
            expires_at
        FROM bookings
        WHERE booking_status = 'pending'
          AND expires_at <= NOW()
        ORDER BY booking_id
    """
    expired_bookings = fetch_all(expired_list_sql)

    update_sql = """
        UPDATE bookings
        SET booking_status = 'cancelled'
        WHERE booking_status = 'pending'
          AND expires_at <= NOW()
    """

    try:
        with transaction.atomic():
            execute_query(update_sql)
    except Exception as e:
        return JsonResponse(send_response(5000, f'Системийн алдаа: {str(e)}', []), status=500)

    return JsonResponse(send_response(2000, 'Амжилттай', {
        'expired_count': len(expired_bookings),
        'expired_bookings': expired_bookings
    }))