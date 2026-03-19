from django.http import JsonResponse
from core.utils import send_response
from core.db import fetch_all, fetch_one


def city_list(request):
    if request.method != 'GET':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    sql = """
        SELECT city_id, city_name
        FROM cities
        ORDER BY city_name
    """
    data = fetch_all(sql)
    return JsonResponse(send_response(2000, 'Амжилттай', data))


def route_search(request):
    if request.method != 'GET':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    from_city = request.GET.get('from')
    to_city = request.GET.get('to')
    date = request.GET.get('date')

    if not from_city or not to_city or not date:
        return JsonResponse(
            send_response(4002, 'from, to, date шаардлагатай', []),
            status=400
        )

    sql = """
        SELECT
            t.trip_id,
            dc.city_name AS departure_city,
            ac.city_name AS arrival_city,
            ds.station_name AS departure_station,
            ast.station_name AS arrival_station,
            t.departure_time,
            t.arrival_time,
            t.base_price,
            b.bus_type,
            b.seat_count,
            o.operator_name
        FROM trips t
        JOIN routes r ON r.route_id = t.route_id
        JOIN cities dc ON dc.city_id = r.departure_city_id
        JOIN cities ac ON ac.city_id = r.arrival_city_id
        JOIN stations ds ON ds.station_id = t.departure_station_id
        JOIN stations ast ON ast.station_id = t.arrival_station_id
        JOIN buses b ON b.bus_id = t.bus_id
        JOIN operators o ON o.operator_id = t.operator_id
        WHERE r.departure_city_id = %s
          AND r.arrival_city_id = %s
          AND DATE(t.departure_time) = %s
          AND t.status = 'active'
        ORDER BY t.departure_time
    """

    data = fetch_all(sql, [from_city, to_city, date])
    return JsonResponse(send_response(2000, 'Амжилттай', data))


def trip_seats(request, trip_id):
    if request.method != 'GET':
        return JsonResponse(send_response(4001, 'Method буруу', []), status=405)

    trip_sql = """
        SELECT
            t.trip_id,
            t.bus_id,
            b.seat_count
        FROM trips t
        JOIN buses b ON b.bus_id = t.bus_id
        WHERE t.trip_id = %s
    """
    trip = fetch_one(trip_sql, [trip_id])

    if not trip:
        return JsonResponse(send_response(4004, 'Trip олдсонгүй', []), status=404)

    seat_sql = """
        SELECT
            bs.seat_number,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM booking_passengers bp
                    JOIN bookings b ON b.booking_id = bp.booking_id
                    WHERE b.trip_id = %s
                      AND bp.seat_number = bs.seat_number
                      AND b.booking_status IN ('pending', 'paid')
                      AND (
                          b.booking_status = 'paid'
                          OR b.expires_at > NOW()
                      )
                )
                THEN 'occupied'
                ELSE 'available'
            END AS seat_status
        FROM bus_seats bs
        WHERE bs.bus_id = %s
        ORDER BY bs.seat_number
    """

    seats = fetch_all(seat_sql, [trip_id, trip["bus_id"]])

    return JsonResponse(send_response(2000, 'Амжилттай', {
        "trip_id": trip_id,
        "seat_count": trip["seat_count"],
        "seats": seats
    }))