import json
from types import SimpleNamespace as NS


class FakeClaude:
    """Returns one canned structured-output response and records the request."""

    def __init__(self, payload: dict | None = None, stop_reason: str = "end_turn", blocks=None):
        self.payload, self.stop_reason, self.blocks = payload, stop_reason, blocks
        self.requests = []
        self.messages = self

    def with_options(self, **kwargs):
        return self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        blocks = self.blocks or [
            NS(type="thinking", thinking="", signature="s"),
            NS(type="text", text=json.dumps(self.payload, ensure_ascii=False)),
        ]
        return NS(content=blocks, stop_reason=self.stop_reason, usage=NS(input_tokens=1, output_tokens=1))


def sourced(value, source):
    return {"value": value, "source": source}


SNEHA = {
    "customer": {
        "name": sourced("Sneha", "నా పేరు స్నేహ"),
        "phone": sourced("9876543210", "9876543210"),
        "language": "te",
    },
    "items": [
        {"type": "designer_blouse", "qty": 1, "notes": "boat neck, back hooks", "source": "డిజైనర్ బ్లౌజ్ ఒకటి"}
    ],
    "measurements": [
        {"item_index": 0, "name": "bust", "value": 34, "unit": "in", "source": "చాతీ 34"},
        {"item_index": 0, "name": "waist", "value": 28, "unit": "in", "source": "నడుము 28"},
    ],
    "delivery_date": sourced("2026-12-22", "ఈ నెల 22 కి కావాలి"),
    "trial_date": sourced(None, None),
    "price": sourced(1800, "1800 అన్నారు"),
    "advance_paid": sourced(500, "500 అడ్వాన్స్ GPay చేశాను"),
    "uncertain_fields": [],
    "questions_for_tailor": [],
}


class TextClaude(FakeClaude):
    """Answers with plain text (morning plan / customer message)."""

    def __init__(self, text: str = "", fail: bool = False):
        super().__init__(blocks=[NS(type="thinking", thinking="", signature="s"), NS(type="text", text=text)])
        self.fail = fail

    def create(self, **kwargs):
        if self.fail:
            raise TimeoutError("slow")
        return super().create(**kwargs)
