from django.http import JsonResponse
from .utils import send_response

def health(request):
    return JsonResponse(send_response(2000, "Backend OK"))