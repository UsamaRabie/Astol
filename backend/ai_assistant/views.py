import logging

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from .services import (
    AIAssistantUnavailable,
    AI_UNAVAILABLE_MESSAGE,
    ask_fleet_ai,
    get_gemini_api_key,
)

logger = logging.getLogger(__name__)


class AIChatView(APIView):
    """
    محادثة المساعد الذكي لنظام أسطول مع تحليل لحظي لقاعدة البيانات
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        message = request.data.get('message', '').strip()
        history = request.data.get('history', [])

        if not message:
            return Response(
                {'error': 'الرسالة مطلوبة'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            result = ask_fleet_ai(
                user_message=message,
                history=history,
                user=request.user
            )
            return Response({
                'success': True,
                'reply': result['reply'],
                'suggestions': result['suggestions'],
                'timestamp': result['timestamp']
            })
        except AIAssistantUnavailable as exc:
            # The assistant is not configured, the key is wrong, or Google is down.
            # Answer with a short Arabic message the chat window can show as-is.
            return Response({
                'success': False,
                'assistant_disabled': exc.code in ('missing_key', 'invalid_key'),
                'code': exc.code,
                'reply': exc.user_message,
                'error': exc.user_message,
                'suggestions': [],
            })
        except Exception:
            logger.exception("AI assistant request failed")
            return Response(
                {
                    'success': False,
                    'reply': AI_UNAVAILABLE_MESSAGE,
                    'error': AI_UNAVAILABLE_MESSAGE,
                    'suggestions': [],
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class AIStatusView(APIView):
    """
    هل المساعد الذكي مفعّل على هذا الجهاز؟ (بدون كشف المفتاح نفسه)
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        enabled = bool(get_gemini_api_key())
        return Response({
            'success': True,
            'enabled': enabled,
            'message': '' if enabled else 'المساعد الذكي غير مفعّل: أضف مفتاح Gemini في backend/.env ثم أعد تشغيل البرنامج.',
        })


class AISuggestionsView(APIView):
    """
    الأسئلة والاقتراحات السريعة الموصى بها للمستخدم
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        suggestions = [
            "ما هي أكثر مركبة استهلكت وقوداً هذا الشهر؟",
            "أكثر سيارة عملت رحلات وأعلى مسافة مقطوعة؟",
            "هل توجد قطع غيار أو زيوت تحتاج استبدال عاجل؟",
            "من هو السائق الأكثر تنفيذاً للرحلات؟",
            "ملخص عام لتكاليف الصيانة والورش الأكثر تعاملاً",
            "كم عدد المركبات الجاهزة والمتاحة للعمل حالياً؟"
        ]
        return Response({
            'success': True,
            'suggestions': suggestions
        })
