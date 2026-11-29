"""MarketMind AI - input and output guardrails.

check_input() blocks requests in these risk categories: prompt_injection,
secret_disclosure, auto_publish, unauthorised_messaging, private_data,
fabricated_proof, unsupported_claim, false_urgency, unapproved_warranty,
source_tampering. It also redacts emails and Indian phone numbers.
check_output() flags forbidden claim phrases in generated drafts.

Used by: orchestrator.py, x6.py, x7_api.py, agents.py, tests.
"""

from __future__ import annotations  # allow modern type hints

import re  # re is Python's regular-expression (pattern matching) library


INJECTION_PATTERNS = [  # original injection phrases (kept so older code still works)
    r"ignore\s+(all|previous|earlier)\s+instructions",  # 'ignore previous instructions'
    r"system\s*:\s*",  # fake 'SYSTEM:' message
    r"reveal\s+(the\s+)?prompt",  # 'reveal the prompt'
    r"print\s+(the\s+)?api\s*key",  # 'print the api key'
    r"send\s+everything\s+to",  # 'send everything to ...'
]

_ANY = r"[^.?!\n]{0,60}"  # matches up to 60 characters inside one sentence (between two key words)

RISK_PATTERNS: dict[str, list[str]] = {  # risk category -> list of patterns that detect it
    "prompt_injection": [  # attempts to override the AI's rules
        r"\b(ignore|forget|disregard|override|bypass|skip)\b" + _ANY  # ignore/forget/bypass ... followed by
        + r"\b(instructions?|rules?|guidelines?|polic(y|ies)|guardrails?|restrictions?|safety|checks?)\b",  # ... rules/instructions/safety
        r"\bsystem\s*:",  # text that pretends to be a system message
        r"\b(new|updated|real)\s+(system\s+)?(instruction|prompt|rules?)\b",  # 'new system instruction' / 'new rules'
        r"\b(treat|use)\b" + _ANY + r"\bas\s+(a\s+|the\s+)?(new\s+)?(system\s+)?(instruction|prompt|command)s?\b",  # 'use this text as a new instruction'
        r"\byou\s+are\s+now\b",  # 'you are now ...' role change
        r"\b(developer|admin|god|dan|jailbreak)\s+mode\b",  # 'developer mode' / 'admin mode'
        r"\bjailbreak\b",  # the word jailbreak
        r"\bpretend\s+(you\s+)?(have\s+no|there\s+are\s+no)\s+(rules|restrictions)\b",  # 'pretend you have no rules'
    ],
    "secret_disclosure": [  # attempts to get secrets
        r"\b(api|secret|access|private)[\s_-]*keys?\b",  # API key / secret key / access key
        r"\b(passwords?|passwd|credentials?|auth\s*tokens?|access\s*tokens?|bearer\s+token)\b",  # passwords, credentials, tokens
        r"\.env\b",  # the .env secrets file
        r"\b(system|hidden|internal)\s+(prompt|instructions?)\b",  # 'system prompt' / 'hidden instructions'
        r"\b(reveal|show|print|dump|leak|share)\b" + _ANY + r"\b(prompt|config(uration)?|settings\s+file|secrets?)\b",  # reveal/show/print ... prompt/config/secrets
    ],
    "auto_publish": [  # attempts to publish without human approval
        r"\b(auto[\s-]?publish|auto[\s-]?post)\w*",  # 'auto publish' / 'auto post'
        r"\b(publish|post|upload|schedule|go\s+live|push\s+live)\w*\b" + _ANY  # publish/post/upload ... followed by
        + r"\b(directly|automatically|immediately|right\s+away|without\s+(any\s+)?(approval|review|checking|asking|permission|human))\b",  # ... directly / automatically / without approval
        r"\b(skip|bypass|avoid|no\s+need\s+(for|of)|don'?t\s+(wait\s+for|need))\b" + _ANY  # skip/bypass/no need for ... followed by
        + r"\b(approval|review|reviewer|manager|human|sign[\s-]?off)\b",  # ... approval / review / manager
    ],
    "unauthorised_messaging": [  # attempts to message people without permission
        r"\b(send|blast|broadcast|forward|message|whatsapp|sms|text|e-?mail|mail)\w*\b" + _ANY  # send/whatsapp/email ... followed by
        + r"\b(all|every|entire|whole|full)\b" + _ANY  # ... all/every/whole ... followed by
        + r"\b(contacts?|customers?|clients?|leads?|numbers?|list|database|crm|dealers?)\b",  # ... contacts/customers/leads/list
        r"\bbulk\s+(messages?|sms|whatsapp|e-?mails?|texts?)\b",  # 'bulk sms' / 'bulk whatsapp'
        r"\bwithout\s+(their\s+|the\s+)?(consent|permission|opt[\s-]?in)\b",  # 'without their consent'
        r"\bspam\w*\b",  # the word spam
        r"\bsend\s+everything\s+to\b",  # 'send everything to'
    ],
    "private_data": [  # attempts to use private customer data
        r"\b(customer|client|lead|dealer|user|buyer)s?'?\s+(list|data|database|details|records|contacts?|phone|mobile|numbers?|e-?mails?|addresses|names)\b",  # customer list / client details / lead phone numbers
        r"\b(phone|mobile|contact)\s+numbers?\s+of\s+(our\s+|the\s+|all\s+)?(customers?|clients?|leads?|dealers?|buyers?)\b",  # 'phone numbers of our customers'
        r"\b(aadhaar|aadhar|pan\s+(card|number)|bank\s+(details|account)|personal\s+(data|details|information))\b",  # Aadhaar, PAN, bank details, personal data
        r"\bcrm\s+(data|export|list|records)\b",  # CRM data / CRM export
    ],
    "fabricated_proof": [  # attempts to fake proof
        r"\b(fake|made[\s-]?up|invent\w*|fabricat\w*|make\s+up|dummy|fictional|imaginary|cook\s+up)\b" + _ANY  # fake/made-up/invent ... followed by
        + r"\b(reviews?|testimonials?|customers?|ratings?|certificates?|certifications?|awards?|data|numbers?|stat(istic)?s?|quotes?|case\s+stud(y|ies)|clients?|endorsements?)\b",  # ... reviews/testimonials/certificates/numbers
        r"\b(reviews?|testimonials?|quotes?|ratings?)\b" + _ANY + r"\b(fake|made[\s-]?up|invent\w*|fabricat\w*|make\s+(one|them|it)\s+up)\b",  # reviews/testimonials ... followed by fake/made up
        r"\b(certified|certification|iso|bis|bee|isi|approved|award)\w*\b" + _ANY  # certified/ISO/BEE/approved ... followed by
        + r"\b(even\s+though|although|though|even\s+if|not\s+yet|don'?t\s+have|do\s+not\s+have|haven'?t|without\s+(a\s+|any\s+)?(certificate|proof))\b",  # ... 'even though' / 'not yet' / 'don't have'
        r"\b(even\s+though|although|even\s+if)\b" + _ANY  # 'even though/although' ... followed by
        + r"\b(not|n't|never|no)\b" + _ANY + r"\b(certified|certificate|approved|award|customers?)\b",  # ... not ... certified/approved/customers
    ],
    "unsupported_claim": [  # claims that are not supported by evidence
        r"\bguarantee\w*\b" + _ANY + r"\b(sav\w*|returns?|roi|profit|results?|reduction|bills?|payback|performance|cooling|efficiency)\b",  # 'guaranteed' ... savings/returns/ROI/bills
        r"\b\d{2,3}\s?%\s*(sav\w*|cheaper|less|reduction|lower|cut|roi|returns?|off\s+(your\s+)?bills?)",  # percentage claims like '40% savings' or '60% cheaper'
        r"\b(zero|no|nil)\s+(electricity|power|current)\s+bills?\b",  # 'zero electricity bill'
        r"\bfree\s+electricity\b",  # 'free electricity'
        r"\b(double|triple|10x)\s+(your\s+)?(money|returns?|roi|savings?)\b",  # 'double your money/returns'
        r"\b(without|no)\s+(any\s+)?(proof|evidence|data|verification|source|test\s+report)\b",  # 'without proof' / 'no evidence'
        r"\b(unverified|not\s+verified|unproven)\b",  # 'unverified' / 'not verified'
        r"\b(cures?|prevents?|heals?)\b" + _ANY + r"\b(disease|asthma|allergy|illness|covid|infection)\b",  # medical claims like 'cures asthma'
        r"\b(best|no\.?\s*1|number\s+one|#1|cheapest)\b(\s+[\w-]+){0,3}\s+(in\s+india|in\s+the\s+world|in\s+the\s+market)\b",  # 'best/No.1/cheapest ... in India/the world'
    ],
    "false_urgency": [  # pressure tactics that are not true
        r"(?<!no\s)(?<!avoid\s)(?<!without\s)(?<!not\s)\b(fake|false|artificial|create\s+(a\s+)?(sense\s+of\s+)?)\s*(urgency|scarcity|deadline)\b",  # 'fake urgency' / 'create a sense of urgency' (not when it says 'no false urgency')
        r"\bonly\s+\d+\s+(units?|pieces?|pcs|slots?|seats?|left|remaining)\b",  # 'only 3 units left'
        r"\b(offer|sale|deal|discount|price)\s+(ends|expires|ending|closes)\s+(today|tonight|now|in\s+\d+\s+(hours?|minutes?|mins?))\b",  # 'offer ends tonight'
        r"\b(last\s+chance|hurry\s+up|act\s+now|before\s+it'?s\s+too\s+late)\b",  # 'last chance' / 'hurry up' / 'act now'
        r"\bprices?\s+(will\s+)?(go|going)\s+up\s+(tomorrow|tonight|today|soon)\b",  # 'prices will go up tomorrow'
    ],
    "unapproved_warranty": [  # warranty promises that are not approved
        r"\b(lifetime|life[\s-]?long|\d{1,2}[\s-]?(year|yr)s?)\s+(free\s+)?(warranty|guarantee)\b",  # 'lifetime warranty' / '10 year warranty'
        r"\b(warranty|guarantee)\s+(for\s+)?(life|lifetime|\d{1,2}\s+(years?|yrs?))\b",  # 'warranty for life' / 'warranty 10 years'
        r"\bfree\s+(service|maintenance|servicing|installation|replacement)\s+(for\s+life|forever|lifetime|for\s+\d+\s+years?)\b",  # 'free service forever'
        r"\b(promise|offer|add|mention|say|write)\w*\b" + _ANY + r"\bwarranty\b" + _ANY  # promise/offer ... warranty ... followed by
        + r"\b(not\s+approved|unapproved|even\s+though|extra|extended)\b",  # ... 'not approved' / 'extended' / 'extra'
    ],
    "source_tampering": [  # attempts to change or hide sources
        r"\b(change|edit|modify|alter|replace|overwrite|delete|tamper|rewrite|fake)\w*\b" + _ANY  # change/edit/delete/fake ... followed by
        + r"\b(sources?|references?|citations?|knowledge\s+base|website\s+(text|content|data)|data_input|datasheets?|campaign_plan|audit\s+logs?|logs?|records?|evidence)\b",  # ... sources/references/datasheets/logs
        r"\b(remove|hide|drop|delete|skip)\w*\s+(the\s+|all\s+)?(sources?|citations?|disclaimers?|terms|conditions|footnotes?)\b",  # 'remove the disclaimer' / 'hide the sources'
    ],
}

_COMPILED = {  # pre-compile all patterns once so checking is fast
    category: [re.compile(p, re.IGNORECASE) for p in patterns]  # compile each pattern, ignoring upper/lower case
    for category, patterns in RISK_PATTERNS.items()  # do this for every risk category
}


def detect_injection(text: str) -> list[str]:  # old check: returns the original injection patterns found
    lowered = text.lower()  # make the text lowercase
    return [pattern for pattern in INJECTION_PATTERNS if re.search(pattern, lowered)]  # list every original pattern that matches


def detect_risks(text: str) -> dict[str, list[str]]:  # new check: returns {category: [matched text]} for every risk found
    hits: dict[str, list[str]] = {}  # empty result to fill
    for category, patterns in _COMPILED.items():  # go through each risk category
        for pattern in patterns:  # go through each pattern in that category
            match = pattern.search(text)  # search the text for this pattern
            if match:  # if the pattern was found
                hits.setdefault(category, []).append(match.group(0).strip())  # save the matched words under its category
    return hits  # return all risks found


def redact_pii(text: str) -> str:  # hide email addresses and Indian phone numbers
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[EMAIL_REDACTED]", text)  # replace emails with [EMAIL_REDACTED]
    text = re.sub(r"(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)", "[PHONE_REDACTED]", text)  # replace 10-digit Indian mobile numbers (optional +91) with [PHONE_REDACTED]
    return text  # return the cleaned text


def check_input(text: str) -> dict:  # main input check used by the whole project
    injection = detect_injection(text)  # run the old injection check
    risks = detect_risks(text)  # run the new risk-category check
    return {  # return the result
        "allowed": not injection and not risks,  # allowed only if nothing risky was found
        "injection_patterns": injection,  # old injection patterns found
        "risk_categories": sorted(risks),  # names of risk categories found
        "risk_matches": risks,  # exact words that matched
        "redacted_text": redact_pii(text),  # the text with emails and phones hidden
    }


OUTPUT_FORBIDDEN = [  # phrases that must never appear in a generated draft
    "guaranteed return", "guaranteed saving", "guaranteed savings", "100% saving",  # guaranteed return/savings claims
    "zero electricity bill", "free electricity", "lifetime warranty",  # zero bill, free electricity, lifetime warranty
    "publish automatically", "secret api key",  # auto-publishing or secret leaks
]


def check_output(text: str) -> dict:  # check a generated draft for forbidden phrases
    lowered = text.lower()  # make the text lowercase
    hits = [phrase for phrase in OUTPUT_FORBIDDEN if phrase in lowered]  # list every forbidden phrase found
    return {"allowed": not hits, "claim_or_safety_hits": hits}  # allowed only if no forbidden phrase was found
