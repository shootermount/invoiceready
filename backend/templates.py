"""Message templates in English and Arabic. They work without any LLM."""
from .validation import Issue

LABELS = {
    "name_en": ("company name", "اسم الشركة"),
    "trn": ("TRN (15 digits)", "رقم التسجيل الضريبي TRN (15 رقمًا)"),
    "tin": ("TIN (10 digits)", "رقم التعريف الضريبي TIN (10 أرقام)"),
    "country_code": ("country code", "رمز الدولة"),
    "emirate": ("emirate", "الإمارة"),
    "city": ("city", "المدينة"),
    "address": ("address", "العنوان"),
    "issue_date": ("issue date (YYYY-MM-DD)", "تاريخ الإصدار (YYYY-MM-DD)"),
    "currency": ("currency", "العملة"),
    "subtotal": ("subtotal", "المبلغ قبل الضريبة"),
    "vat": ("VAT", "ضريبة القيمة المضافة"),
    "total": ("total", "الإجمالي"),
}
INTRO = {
    "request": ("We are preparing our records for e-invoicing in the UAE and need your help to complete your data.",
                "نقوم بتجهيز سجلاتنا للفوترة الإلكترونية في دولة الإمارات ونحتاج إلى مساعدتكم لاستكمال بياناتكم."),
    "follow_up": ("Thank you for your reply. A few details are still missing or did not pass our checks.",
                  "شكرًا لردكم. لا تزال بعض البيانات ناقصة أو لم تجتز عمليات التحقق لدينا."),
    "reminder": ("This is a friendly reminder: we have not yet received the details below.",
                 "تذكير ودي: لم نستلم بعد البيانات المذكورة أدناه."),
}

# A word the local LLM must keep when it rewords the English opening.
KEEP = {"request": "e-invoicing", "follow_up": "details", "reminder": "reminder"}


def _item(issue: Issue, invoice_numbers: dict[str, str]) -> tuple[str, str]:
    en, ar = LABELS[issue.field]
    if issue.code == "total_mismatch":
        en, ar = "subtotal, VAT and total", "المبلغ قبل الضريبة وضريبة القيمة المضافة والإجمالي"
        why_en, why_ar = "the amounts do not add up", "المبالغ غير متطابقة"
    elif issue.code == "tin_trn_mismatch":
        en, ar = "TRN and TIN", "رقم التسجيل الضريبي TRN ورقم التعريف الضريبي TIN"
        why_en, why_ar = "the TIN must equal the first 10 digits of the TRN", "يجب أن يطابق TIN أول 10 أرقام من TRN"
    elif issue.code == "required_missing":
        why_en, why_ar = "missing", "غير متوفر"
    else:
        why_en, why_ar = f"we have \"{issue.value}\", which is not valid", f"المسجل لدينا \"{issue.value}\" وهو غير صحيح"
    if issue.entity_type == "invoice":
        number = invoice_numbers.get(issue.entity_id, "")
        en, ar = f"Invoice {number}, {en}", f"الفاتورة {number}، {ar}"
    return f"- {en}: {why_en}", f"- {ar}: {why_ar}"


def build_message(kind: str, customer: dict, issues: list[Issue], invoice_numbers: dict[str, str],
                  remarks: list[str] = (), intro_en: str | None = None) -> tuple[str, str]:
    items = list(dict.fromkeys(_item(i, invoice_numbers) for i in issues))
    default_en, intro_ar = INTRO[kind]
    notes = "".join(f"\nNote: {r}." for r in remarks)
    en = (f"Dear {customer['name_en'] or 'customer'} team,\n\n{intro_en or default_en}\n\nPlease confirm:\n"
          + "\n".join(e for e, _ in items) + (f"\n{notes}" if notes else "")
          + "\n\nPlease reply with one value per line, for example \"TRN: ...\".\n\nThank you,\nFinance team")
    ar = (f"السادة {customer['name_ar'] or customer['name_en'] or 'العميل'} المحترمين،\n\n{intro_ar}\n\nيرجى تأكيد ما يلي:\n"
          + "\n".join(a for _, a in items)
          + "\n\nيرجى الرد بكتابة كل قيمة في سطر منفصل.\n\nمع الشكر،\nالإدارة المالية")
    return en, ar
