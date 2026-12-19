"""What a run would cost, from the price list of the provider itself (OpenRouter publishes one at
/models). A provider without one gets no figure: a made-up price would be worse than none."""

import logging

log = logging.getLogger("gobsmart.prices")


def price(client, end: dict, speech: bool = False):
    """(dollars per input unit, per output token) of the endpoint's model, or None. Units are tokens
    for a language model and characters for speech."""
    try:
        reply = client.get(f"{end['base_url']}/models", params={"output_modalities": "speech"} if speech else None,
                           headers={"Authorization": f"Bearer {end['api_key']}"} if end["api_key"] else {}, timeout=5)
        listed = next(m for m in reply.json()["data"] if m["id"] == end["model"])["pricing"]
        return float(listed["prompt"]), float(listed["completion"])
    except Exception as error:   # no list, no entry, unreachable: the question is asked without a figure
        log.info("No price for %s (%s)", end["model"], type(error).__name__)
        return None


def estimate(settings, client, plan: dict) -> dict:
    """{"rewrite": dollars, "speech": dollars} for a dry run; None where paid work has no known price."""
    cost = {"rewrite": 0.0, "speech": 0.0}
    if plan["rewrite_cards"] and plan["rewrite_paid"]:
        known = price(client, settings.llm("rewrite"))
        cost["rewrite"] = known and known[0] * plan["rewrite_tokens_in"] + known[1] * plan["rewrite_tokens_out"]
    known = {}
    for lang, chars in plan["paid_chars"].items():
        end = settings.endpoint(lang)
        if end["model"] not in known:
            known[end["model"]] = price(client, end, speech=True)
        each = known[end["model"]]
        cost["speech"] = None if each is None or cost["speech"] is None else cost["speech"] + each[0] * chars
    return cost
