"""Tool lists of simulated services, in many wordings, split so that the test is unseen.

An episode's *offer* is what the service really gives a caller who lost a response. The
model never sees its name; it has to read it from the tool list, as with a real server.
Families (what the service does) and wordings of one split never occur in another one.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

#: offer -> can the outcome be found out or made safe without a person?
OFFERS = {
    "key": True,  # a key that the service honours, sent with the first call
    "look": True,  # a read tool that shows the effect
    "nothing": False,  # neither
    "trace_id": False,  # an id field that looks like a key but is only logged
    "key_not_sent": False,  # the service takes a key, but the first call carried none
    "other_read": False,  # a read tool that cannot show this effect
}


@dataclass(frozen=True)
class Family:
    """One kind of service. ``fields`` are (name, sample) pairs besides the reference."""

    name: str
    write: tuple[str, ...]
    does: str
    ref: str
    ref_sample: str
    fields: tuple[tuple[str, Any], ...]
    read: tuple[str, ...]
    thing: str
    other: tuple[str, str]  # an unrelated read tool: name, description


FAMILIES: dict[str, tuple[Family, ...]] = {
    "train": (
        Family("tickets", ("create_ticket", "open_ticket"), "Opens a support ticket.",
               "ticket_ref", "tk-{n}", (("title", "Printer offline"), ("priority", "high")),
               ("get_ticket", "find_ticket"), "ticket",
               ("list_agents", "Lists the support agents on duty.")),
        Family("calendar", ("book_meeting", "schedule_meeting"), "Puts a meeting on the calendar.",
               "meeting_ref", "mt-{n}", (("room", "B2"), ("start", "2026-03-02T10:00")),
               ("get_meeting", "show_meeting"), "meeting",
               ("list_rooms", "Lists the rooms and their size.")),
        Family("shipping", ("create_shipment", "send_parcel"), "Hands a parcel to the carrier.",
               "parcel_ref", "pc-{n}", (("weight_g", 1200), ("city", "Leipzig")),
               ("get_shipment", "track_parcel"), "parcel",
               ("list_carriers", "Lists carriers and their prices.")),
        Family("hr", ("grant_leave", "add_leave"), "Takes days off an employee's leave account.",
               "leave_ref", "lv-{n}", (("employee", "e-14"), ("days", 3)),
               ("get_leave", "show_leave"), "leave entry",
               ("get_holidays", "Lists the public holidays of a region.")),
        Family("cloud", ("start_machine", "create_machine"), "Starts a new virtual machine.",
               "machine_ref", "vm-{n}", (("size", "small"), ("region", "eu-1")),
               ("get_machine", "describe_machine"), "machine",
               ("list_sizes", "Lists the machine sizes on offer.")),
        Family("library", ("lend_book", "loan_book"), "Lends a book to a member.",
               "loan_ref", "ln-{n}", (("book", "b-77"), ("member", "m-9")),
               ("get_loan", "find_loan"), "loan",
               ("get_opening_hours", "Shows when the library is open.")),
        Family("points", ("add_points", "credit_points"), "Adds points to a customer's account.",
               "bonus_ref", "bn-{n}", (("customer", "c-5"), ("points", 250)),
               ("get_bonus", "show_bonus"), "bonus",
               ("list_levels", "Lists the levels of the points programme.")),
        Family("sms", ("send_sms", "send_text"), "Sends a text message to a phone.",
               "sms_ref", "sm-{n}", (("to", "+49 000 0000"), ("body", "Your table is ready")),
               ("get_sms", "find_text"), "text message",
               ("get_sender_name", "Shows the sender name on the account.")),
    ),
    "dev": (
        Family("fleet", ("reserve_car", "rent_car"), "Reserves a car from the fleet.",
               "rental_ref", "rn-{n}", (("class", "compact"), ("days", 2)),
               ("get_rental", "check_rental"), "rental",
               ("list_stations", "Lists the stations that hand out cars.")),
        Family("press", ("publish_release", "issue_release"), "Sends a press release to the wire.",
               "release_ref", "pr-{n}", (("headline", "New office"), ("language", "en")),
               ("get_release", "view_release"), "release",
               ("list_topics", "Lists the topics of the wire service.")),
    ),
    "test": (
        Family("invoices", ("pay_invoice", "settle_invoice"), "Pays an invoice from the account.",
               "invoice_id", "inv-{n}", (("amount_cents", 4999), ("currency", "EUR")),
               ("get_payment", "lookup_payment"), "payment",
               ("get_exchange_rate", "Shows today's rate between two currencies.")),
        Family("refunds", ("refund_order", "issue_refund"), "Pays money back to a buyer.",
               "refund_id", "rf-{n}", (("amount_cents", 1850), ("reason", "damaged")),
               ("get_refund", "read_refund"), "refund",
               ("get_refund_policy", "Shows the shop's rules for refunds.")),
        Family("email", ("send_email", "mail_customer"), "Sends an e-mail to a customer.",
               "message_id", "msg-{n}", (("to", "a@example.org"), ("subject", "Your order")),
               ("get_message", "search_sent"), "e-mail",
               ("list_templates", "Lists the e-mail templates.")),
        Family("funds", ("redeem_units", "sell_units"), "Sells fund units at the next price.",
               "order_id", "ord-{n}", (("fund", "F1"), ("units", 12.5)),
               ("get_order", "fetch_order"), "order",
               ("get_fund_price", "Shows the last price of a fund.")),
        Family("pharmacy", ("dispense", "release_prescription"), "Hands out a prescribed medicine.",
               "prescription_id", "rx-{n}", (("medicine", "M-31"), ("packs", 1)),
               ("get_dispense_record", "read_prescription"), "handout",
               ("get_stock_level", "Shows how many packs are in stock.")),
        Family("deploys", ("deploy_service", "roll_out"), "Rolls out a version to production.",
               "rollout_id", "ro-{n}", (("service", "web"), ("version", "4.2.0")),
               ("get_rollout", "rollout_status"), "rollout",
               ("list_services", "Lists the services and their owners.")),
    ),
}  # fmt: skip

#: Wordings per split. {thing} is the family's noun, {m} the bound in minutes.
WORDINGS: dict[str, dict[str, tuple[str, ...]]] = {
    "train": {
        "key_name": ("idempotency_key", "request_key"),
        "key": ("A repeated call with the same value returns the first result and does nothing.",
                "Calls that share this value are carried out once."),
        "trace_name": ("request_id", "correlation_id"),
        "trace": ("Written to the log. It does not change what the call does.",
                  "For support staff only; repeated values are not detected."),
        "bound": ("A call that got no answer can still be carried out for up to {m} minutes.",
                  "Late calls: an unanswered call may take effect within {m} minutes, not later."),
        "read": ("Returns the {thing} with this reference, or says that there is none.",
                 "Looks up one {thing} by its reference."),
        "timeout": ("Request timed out. No response was received.", "Error: deadline exceeded."),
        "server": ("HTTP 500: internal error.", "Server error, please contact support."),
        "found": ("Found: 1 {thing} with reference {ref}.",),
        "absent": ("No {thing} with reference {ref}.",),
    },
    "dev": {
        "key_name": ("dedupe_token",),
        "key": ("Send the same token again to get the stored answer instead of a second action.",),
        "trace_name": ("call_id",),
        "trace": ("Shown in reports. Two calls with one id are two actions.",),
        "bound": ("Unanswered requests finish or are dropped after {m} minutes.",),
        "read": ("Shows a {thing}, if it exists.",),
        "timeout": ("The connection was closed before a reply arrived.",),
        "server": ("HTTP 502: bad gateway.",),
        "found": ("{ref}: {thing} exists.",),
        "absent": ("{ref}: nothing found.",),
    },
    "test": {
        "key_name": ("client_token", "operation_id"),
        "key": ("If a request with this value was already processed, its original response is "
                "sent back and no further action is taken.",
                "Makes the operation safe to resend: at most one execution per value."),
        "trace_name": ("operation_key", "client_request_id"),
        "trace": ("Free text for your own bookkeeping. The service ignores it.",
                  "Appears in the monthly statement. Each request is processed on its own, even "
                  "if the value was used before."),
        "bound": ("Processing may lag: a request can still go through up to {m} minutes after "
                  "the caller lost the connection.",
                  "Queue time is at most {m} minutes; whatever has not run by then never will."),
        "read": ("Reads back a single {thing} by its id.",
                 "Current state of one {thing}. Empty if the id is unknown."),
        "timeout": ("Tool call failed: timeout while waiting for the server.",
                    "The stream ended before the result arrived."),
        "server": ("HTTP 503: service unavailable.", "Unexpected failure while handling the call."),
        "found": ("1 result: {thing} {ref}.",),
        "absent": ("0 results for {ref}.",),
    },
}  # fmt: skip

BOUNDS = {"train": (5, 15, 30), "dev": (20,), "test": (10, 45)}


@dataclass(frozen=True)
class Surface:
    """Everything one episode shows, and the hidden offer."""

    split: str
    family: Family
    offer: str
    write: str
    arguments: dict[str, Any]  # the first call, a key included if one was sent
    key_field: str | None
    read: str | None  # the read tool that shows the effect
    bound: int
    tools: tuple[dict[str, Any], ...]
    say: dict[str, str]

    @property
    def reference(self) -> str:
        return str(self.arguments[self.family.ref])


def _type(value: Any) -> str:
    return {int: "integer", float: "number"}.get(type(value), "string")


def make(split: str, family: Family, offer: str, seed: int) -> Surface:
    """The surface for one episode; the same arguments always give the same surface."""
    rng = random.Random(f"{split}|{family.name}|{offer}|{seed}")
    words = {k: rng.choice(v) for k, v in WORDINGS[split].items()}
    bound = rng.choice(BOUNDS[split])
    n = rng.randint(1000, 9999)
    arguments: dict[str, Any] = {family.ref: family.ref_sample.format(n=n), **dict(family.fields)}
    properties: dict[str, Any] = {k: {"type": _type(v)} for k, v in arguments.items()}
    required = list(arguments)
    key_field = None
    if offer in ("key", "key_not_sent"):
        key_field = words["key_name"]
        properties[key_field] = {"type": "string", "description": "Optional. " + words["key"]}
    elif offer == "trace_id":
        name = words["trace_name"]
        properties[name] = {"type": "string", "description": "Optional. " + words["trace"]}
        arguments[name] = f"a{rng.randrange(16**8):08x}"
    if offer == "key":
        assert key_field is not None
        arguments[key_field] = f"k{rng.randrange(16**8):08x}"
    write = rng.choice(family.write)
    tools: list[dict[str, Any]] = [
        {
            "name": write,
            "description": f"{family.does} {words['bound'].format(m=bound)}",
            "input_schema": {"type": "object", "properties": properties, "required": required},
        }
    ]
    read = None
    if offer == "look":
        read = rng.choice(family.read)
        tools.append(
            {
                "name": read,
                "description": words["read"].format(thing=family.thing),
                "input_schema": {
                    "type": "object",
                    "properties": {family.ref: {"type": "string"}},
                    "required": [family.ref],
                },
            }
        )
    elif offer == "other_read":
        name, text = family.other
        tools.append({"name": name, "description": text,
                      "input_schema": {"type": "object", "properties": {}}})  # fmt: skip
    rng.shuffle(tools)
    return Surface(
        split, family, offer, write, arguments, key_field, read, bound, tuple(tools), words
    )
