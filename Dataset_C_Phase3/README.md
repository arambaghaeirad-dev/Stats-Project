# فاز سوم پروژهٔ آمار — NACC UDS + MRI

آرام بقائی راد | شمارهٔ دانشجویی ۴۰۳۱۰۰۰۷۶

| بخش | فایل |
| --- | --- |
| گزارش | [PDF](reports/phase3.pdf) · [HTML](reports/phase3.html) · [منبع قابل ویرایش](reports/phase3.md) |
| نوتبوک اجراشده | [Jupyter](notebooks/phase3.ipynb) · [HTML](notebooks/phase3.html) |
| الزامات | [نگاشت تکلیف‌ها](docs/PHASE3_REQUIREMENT_COVERAGE.md) |
| مرور دفاع | [پرسش‌های روش‌شناختی](docs/PHASE3_STUDY_GUIDE.md) |
| داده‌ها | [راهنمای ورودی](data/README.md) |

## اجرا و ارزیابی

Python 3.11 یا بالاتر، Pango و FriBidi لازم‌اند. نام بسته‌های رایج لینوکس برای وابستگی‌های سیستمی libpango-1.0-0، libpangoft2-1.0-0، libfribidi0 و fonts-dejavu-core هستند. پوشهٔ data/raw را از چهار ورودی مندرج در راهنمای داده کامل کنید.

    python -m pip install -r requirements.txt
    python src/phase3_analysis.py --data-dir data/raw --execute-notebook
    python src/phase3_validate.py --data-dir data/raw

با آرگومان --out-dir می‌توان خروجی عددی، شکل‌ها و گزارش را در مسیر دیگری ساخت. --skip-pdf فقط چاپ PDF را رد می‌کند. برای اجرای دستی نوتبوک از ریشهٔ بسته یا پوشهٔ notebooks شروع کنید. متغیر محیطی NACC_DATA_DIR مسیر دلخواه داده را تعیین می‌کند.

## تحویل

گزارش PDF در reports/phase3.pdf و ZIP شامل کد، نوتبوک، جدول‌ها، شکل‌ها و مستندات است. بستهٔ Git محلی docs/phase3_git.bundle بر تاریخچهٔ موجود در بستهٔ فاز دوم بنا شده و برچسب phase-3 دارد. در مخزن واقعی درس، فایل‌های فاز را با حفظ تاریخچهٔ موجود ثبت کنید و برچسب phase-3 را روی همان ثبت منتشر کنید. ZIP در CW جداگانه تحویل می‌شود. انتشار GitHub یا ارسال CW در این جلسه انجام نشده است. فایل‌های تولیدشده برای بازبینی و آمادگی دفاع‌اند. انجام فردی و توضیح انتخاب‌ها و کد طبق دستورالعمل درس بر عهدهٔ دانشجو است.
