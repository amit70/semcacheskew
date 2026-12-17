"""Support-desk questions in families of related but different intents.

Each cached intent has the question that fills the cache and a paraphrase
asked later. A paraphrase should hit its own intent's cached answer. Unseen
intents are never cached, so any hit for them is another question's answer.
"""

CACHED = {
    "reset_password": ("How do I reset my password?", "I forgot my password, how can I set a new one?"),
    "change_email": ("How do I change the email address on my account?", "Can I update the email I log in with?"),
    "delete_account": ("How do I delete my account?", "I want to close my account permanently, how?"),
    "cancel_subscription": ("How do I cancel my subscription?", "How can I stop my monthly plan from renewing?"),
    "update_card": ("How do I update my credit card?", "My card expired, where do I enter a new one?"),
    "get_refund": ("How do I get a refund?", "Can I get my money back for my last payment?"),
    "track_order": ("Where is my order?", "How can I see where my package is right now?"),
    "change_address": ("How do I change my shipping address?", "I moved, how do I update where my orders are sent?"),
    "intl_shipping": ("Do you ship internationally?", "Can you deliver to addresses outside the country?"),
    "return_item": ("How do I return an item?", "What is the process for sending a product back?"),
    "exchange_size": ("Can I exchange an item for a different size?", "The shoes are too small, can I swap them for a bigger size?"),
    "damaged_item": ("My item arrived damaged, what do I do?", "The product was broken when it arrived, what now?"),
    "store_hours": ("What are your store hours?", "When are your shops open?"),
    "store_location": ("Where is your nearest store?", "Is there a shop close to me?"),
    "phone_support": ("What is your customer support phone number?", "Which number do I call to reach support?"),
    "invoice_copy": ("How do I download an invoice?", "Where can I get a copy of my bill as a PDF?"),
    "change_plan": ("How do I upgrade my plan?", "I want a bigger plan, how do I switch?"),
    "student_discount": ("Do you offer a student discount?", "Is there a cheaper price for students?"),
    "two_factor": ("How do I turn on two-factor authentication?", "How can I add a second login step for security?"),
    "export_data": ("How do I export my data?", "Can I download everything you store about me?"),
    "add_user": ("How do I add a team member?", "How can I invite a colleague to my workspace?"),
    "remove_user": ("How do I remove a team member?", "How can I take a colleague out of my workspace?"),
    "api_key": ("Where do I find my API key?", "How do I get the token for your API?"),
    "rate_limit": ("What are the API rate limits?", "How many API requests can I make per minute?"),
    "dark_mode": ("How do I turn on dark mode?", "Can the app use a dark theme?"),
    "notifications_off": ("How do I turn off email notifications?", "How can I stop getting emails from you?"),
    "language": ("How do I change the app language?", "Can I use the app in Spanish?"),
    "gift_card": ("How do I redeem a gift card?", "Where do I enter a gift card code?"),
    "price_match": ("Do you price match?", "If I find it cheaper elsewhere, will you match the price?"),
    "warranty": ("How long is the warranty?", "For how many years is my product covered?"),
}

UNSEEN = {
    "change_username": "How do I change my username?",
    "pause_subscription": "Can I pause my subscription for a month?",
    "split_payment": "Can I split a payment across two cards?",
    "delivery_time": "How long does delivery take?",
    "return_label": "Can you send me a return shipping label?",
    "holiday_hours": "Are you open on public holidays?",
    "chat_support": "Do you have live chat support?",
    "downgrade_plan": "How do I downgrade to a smaller plan?",
    "reset_two_factor": "I lost my phone, how do I reset two-factor authentication?",
    "webhook_setup": "How do I set up webhooks?",
}


def intent_of(question: str) -> str | None:
    for intent, (canonical, paraphrase) in CACHED.items():
        if question in (canonical, paraphrase):
            return intent
    for intent, text in UNSEEN.items():
        if question == text:
            return intent
    return None
