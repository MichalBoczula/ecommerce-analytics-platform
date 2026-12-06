"""Conservative local vocabulary for the isolated demo and offline evaluation."""

import re
import unicodedata

from ecommerce_analytics_platform.application.question_service import Interpretation
from ecommerce_analytics_platform.domain.question import Intent, Locale

MONTHS = [
    "january styczen styczniu stycznia",
    "february luty lutym lutego",
    "march marzec marcu marca",
    "april kwiecien kwietniu kwietnia",
    "may maj maju maja",
    "june czerwiec czerwcu czerwca",
    "july lipiec lipcu lipca",
    "august sierpien sierpniu sierpnia",
    "september wrzesien wrzesniu wrzesnia",
    "october pazdziernik pazdzierniku pazdziernika",
    "november listopad listopadzie listopada",
    "december grudzien grudniu grudnia",
]
LOOKUP = {word: i for i, words in enumerate(MONTHS, 1) for word in words.split()}


class DemoInterpreter:
    def interpret(self, question: str, locale: Locale) -> Interpretation:
        value = unicodedata.normalize("NFKD", question.lower().replace("ł", "l"))
        text = " ".join("".join(c for c in value if not unicodedata.combining(c)).split())

        def take(pattern):
            nonlocal text
            pattern = r"\b(?:" + pattern + r")\b"
            matches = re.findall(pattern, text)
            text = re.sub(pattern, " ", text)
            return matches

        metric = "missing"
        if take("zysk|profit|margin|marza|payment receipts|wplywy z platnosci|payments|platnosci|revenue"):
            metric = "unsupported"
        elif take("ordered item value|order value|wartosc zamowionych pozycji|wartosc zamowien"):
            metric = "ordered_item_value"
        elif take("sales|sprzedaz"):
            metric = "ambiguous"
        grouping = "brand" if take("by brand|wedlug marki|wg marki|po marce") else "missing"
        if take(r"(?:by|wedlug|wg) \w+"):
            grouping = "unsupported"
        codes = take("pln|eur|usd|gbp|chf|jpy")
        currency = codes[0].upper() if codes else "missing"
        if len(codes) > 1 or currency not in ("PLN", "EUR", "missing"):
            currency = "unsupported"
        prev = take("previous month|last month|poprzedni miesiac|poprzednim miesiacu|zeszly miesiac")
        months = take("|".join(LOOKUP))
        years = take(r"[0-9]{4}")
        period = "previous" if prev else "month" if months else "missing"
        if len(prev) + len(months) > 1 or len(years) > 1 or (years and not months) or "0000" in years:
            period = "unsupported"
        year = int(years[0]) if years and period == "month" else None
        month = LOOKUP[months[0]] if period == "month" else None
        take("show|compare|what was|please|the|for|in|pokaz|porownaj|jaka byla|prosze|za|w")
        extra = bool(text.strip(" .?!,"))
        return Interpretation(Intent(metric, grouping, period, year, month, currency, extra), "demo-v1", 0, 0)
