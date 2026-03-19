def send_response(code=2000, message='Амжилттай', data=None):
    return {
        "resultCode": code,
        "resultMessage": message,
        "data": data if data else []
    }