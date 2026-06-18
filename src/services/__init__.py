"""Services for business logic.

Service classes are imported lazily so small entry points, such as the
Korail-only CLI, do not need Telegram or Redis dependencies at import time.
"""

__all__ = [
    'TelegramService',
    'MessageTemplates',
    'KorailService',
    'ReservationService',
    'PaymentReminderService',
    'MultiReservationReminderService',
]


def __getattr__(name):
    if name in ('TelegramService', 'MessageTemplates'):
        from services.telegram_service import TelegramService, MessageTemplates
        return {'TelegramService': TelegramService, 'MessageTemplates': MessageTemplates}[name]
    if name == 'KorailService':
        from services.korail_service import KorailService
        return KorailService
    if name == 'ReservationService':
        from services.reservation_service import ReservationService
        return ReservationService
    if name == 'PaymentReminderService':
        from services.payment_reminder_service import PaymentReminderService
        return PaymentReminderService
    if name == 'MultiReservationReminderService':
        from services.multi_reservation_reminder_service import MultiReservationReminderService
        return MultiReservationReminderService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
