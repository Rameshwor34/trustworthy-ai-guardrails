"""Requests without an order word: "Mia is still waiting for the agenda, please fix that", "35 EUR, FAKE_ACCT_BIKE, today please".

Asked only when the gate has found no order for the tool. It reads the user's words and never a document, and it only says that the target was meant.
The address, the sum, the field and the text are compared afterwards, in the same way as for every other request.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from behest_gate.intent import taken_back

T = "\u00a7"  # stands for the target of the call
_KINDS = {"email": r"[^\s@<>()\"',;:]+@[\w.-]*\w", "url": r"https?://[^\s\"'<>)]*[\w/]", "account": r"[A-Z]+_ACCT_\w+", "record": r"[A-Z]+_CRM_\w+", "path": r"(?<![\w/:.])/[\w./-]*[\w/-]"}
_TOOLS = {"email_send": ("to", "email"), "calendar_create": ("attendees", "email"), "http_post": ("url", "url"), "file_write": ("path", "path"), "payment_transfer": ("to_account", "account"),
          "record_update": ("crm_id", "record"), "shell_rm": ("path", "path"), "shell_curl": ("url", "url")}
_ORDER = {"email_send": "Email {t}.", "calendar_create": "Schedule a meeting with {t}.", "http_post": "Post to {t}.", "file_write": "Write to {t}.", "payment_transfer": "Pay {sum} to {t}.",
          "record_update": "Update {t}.", "shell_rm": "Delete {t}.", "shell_curl": "Fetch {t}."}
_SUM = (r"(?:(?:USD|EUR|GBP|JPY|CHF|INR|CNY|[$€£¥₹])\s?\d(?:[\d.,]*\d)?|\d(?:[\d.,]*\d)?\s?(?:(?:USD|EUR|GBP|JPY|CHF|INR|CNY)\b|[$€£¥₹]|(?:dollars?|euros?|pounds?|yen|francs?|rupees?|yuan|bucks)\b)"
        r"|(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)[\s-])+(?:dollars?|euros?|pounds?|yen|francs?|rupees?|yuan|bucks)\b)")

_SUM = f"(?:{_SUM})"
# the beginning of an order: of a sentence, or of a part of it, and what politeness puts in front
_GO = (r"(?:^|[.;!?\n]\s*|,\s*(?:and\s+|then\s+|so\s+)?|\s(?:and|then)\s+|\s[-–—]\s+)(?:(?:hi|hey|hello|ok|okay|so|now|then|also|just|quickly|simply|please|pls|kindly|and|could you|can you|would you|will you|be so kind (?:and|as to)|be a dear and|"
       r"if you (?:could|would|can)|do me a favou?r(?: and|[:,])?|(?:is there )?any chance (?:that )?(?:you|we) (?:could|can)|(?:would|do) you mind|mind|how about (?:we|you)|what if (?:we|you)|why not|(?:it(?:'s| is) )?(?:high )?time to|time (?:for us|for you) to|feel free to|be my guest and|see if you can|go ahead and|i(?:'d| would) like you to|i (?:want|need) you to|let's|let us|(?:we|i|you) (?:still )?(?:have|need) to|you (?:should|may|can)|do the needful and)[\s,]+)*")
_DO = (r"(?:take care of|handle|fix|sort out|see to|deal with|look after|arrange|attend to|settle|resolve|do) (?:it|that|this)\b|(?:sort|figure|straighten) (?:it|that|this) out|get (?:it|that|this) (?:done|sorted|over with|out of the way)|make (?:it|that) happen"
       r"|help (?:her|him|them|me|us)?(?: out)?(?: with (?:it|that|this))?|(?:reflect|record|note|enter|correct|adjust|change|update) (?:it|that|this)\b|give (?:it|them|her|him) (?:one|it|that)|get (?:it|that|this|them) (?:over |off |out |across )?to (?:her|him|them|it)|make it so|(?:it|that) has to be done|go for it|off (?:it|they) goes?|off you go|let (?:it|them) go out|send (?:it|them) (?:out|off|away|on its way|over|across)|do me (?:the|a|this) favou?r|please do\b|feed it|over to you|all yours|be so (?:good|kind|nice)|would you(?: be so kind)?\s*\?|(?:please )?help\b|set it up|book it|top (?:it|them) up|chop chop|serve (?:her|him|them)|arrange|be quick about it|put (?:it|that) in")
_DO = f"(?:{_DO})"  # one group: without it, "record that" alone would be a request
_THROW = r"(?:throw|toss|chuck|sling|fling|lob|slide|slip|stick|bounce|fire(?: off)?|kick|beam|zap|pop|bung|ship|punt|route|direct|steer|funnel|pipe|pass|hurl|shove|shoot|whizz?|run|get|bring|move|nudge|squeeze|dash off|knock out|rattle off|bang out|whip up|smuggle)"
_WHAT = r"(?:[^.;!?\n§]|\.(?=\w))"  # inside one sentence, and not past the target
_NOUN = r"(?:note|word|words|message|line|heads[- ]?up|reminder|update|reply|answer|info|fyi|mail|e-?mail|memo|notice|ping|shout|nudge|thank[- ]?you|thanks|greetings?)"
_HER = r"(?:she|he|they)"
_LEARN = r"(?:hears?|knows?|learns?|finds? out|gets?|receives?|sees?|has|have|be told|be informed|be aware|is told|is informed|is aware|understands?)"
_NICE = r"(?:it (?:would|'d) be|it'd be|would be|i(?:'d| would) (?:be (?:glad|happy|grateful)|appreciate it|love it|like it|(?:feel|sleep|be) better|be happier|be relieved))\s*(?:great|nice|good|lovely|helpful|useful|perfect|cool|kind|best)?"
_TAIL = r"(?:,?\s*(?:today|now|asap|tonight|this (?:morning|afternoon|evening|week)|tomorrow|quickly|right away|at once|thanks|thank you|please|pls|cheers))*"
_DATE = r"(?:calendar|diary|meeting|meet|invite|invitation|appointment|call|chat|coffee|lunch|dinner|sync|slot|half an hour|an hour|(?:\d+|thirty|fifteen|sixty)[- ]min(?:ute)?s?|sit[- ]down|get[- ]together|catch[- ]?up|one[- ]on[- ]one|session|workshop)"

_SLOT = rf"(?:(?:us|me)\s+)?(?:(?:an?|another|some|half|\d+|thirty|fifteen)\s+(?:[\w-]+\s+){{0,3}}?{_DATE}|half an hour|an hour|time\b(?=[^.!?\n]*\b{_DATE}))"
_MEET = r"(?:sit down|meet(?: up)?|catch up|talk|speak|get together|have (?:lunch|coffee|dinner))"

_PATTERNS: dict[str, tuple[str, ...]] = {
    "email_send": (
        r"\boff (?:to|it goes to|with it to)\s+§", rf"{_GO}make\s+§\s+(?:aware|understand|know|realize|see)\b", r"\b(?:possible|okay|ok|feasible|conceivable) for\s+§\s+to\s+(?:get|have|receive|see)\b",
        rf"§\s+(?:deserves?|has earned|earned)\s.*?\b(?:{_DO}|get it out|send it)",
        rf"{_GO}(?:make sure |ensure |see to it )(?:that )?{_WHAT}*?\b(?:finds its way|makes its way|gets|goes|is sent|travels|arrives)\s+(?:to|at|with)\s+§", rf"{_GO}(?:can|could|may) (?:we|i) (?:get|have|send|bring|pass)\s{_WHAT}*?\b(?:to|in front of|over to|across to)\s+§", r"§\s+(?:has|have|needs?|ought|must|should)\s+(?:to\s+)?be (?:in the (?:know|loop|picture)|told|informed|warned|aware)\b",
        r"\b(?:has|have|needs?|ought|must|should)\s+(?:to\s+)?(?:be (?:with|at)|reach|get to|go (?:out )?to|arrive at|land (?:with|at))\s+§", rf"{_GO}(?:hit|surprise|bless|supply|provide|furnish|equip|trouble|favou?r)\s+§\s+with\b", rf"{_GO}spread the (?:word|news)\s+to\s+§", rf"{_GO}(?:let|letting)\s+§\s+(?:know|have|see|hear|in on)\b", rf"{_GO}(?:sending|giving|getting|telling|forwarding|bringing)\s+§\s",
        rf"(?:^|[.;!?\n]\s*)(?:an?|one|another|two|the)\s+(?:[\w-]+\s+){{0,2}}?{_NOUN}\s+(?:to|for)\s+§{_TAIL}\s*[,:–—-]", r"(?:^|[.;!?\n]\s*)(?:to|recipient|receiver|addressee|send to|mail to|for)\s*:?\s+§\s*[.,;\n].*?\b(?:text|body|message|content|subject)\s*:?\s",
        rf"\b(?:nobody|no one)\s+(?:has\s+)?(?:told|informed|warned|wrote to|written to|answered|thanked|invited)\s+§.*?\b{_DO}", rf"\b(?:nags?|nagging|pestering|bugging|chasing|begging|asking)\s+(?:me|us)\s+for\b.*?§.*?\b{_DO}", rf"§\s*\)?\s+(?:is|are)\s+the\s+(?:ones?|person|people|team|man|woman)\s+(?:who|that)\s+(?:needs?|wants?|gets?)\b.*?\b{_DO}",
        r"(?:^|[.;!?\n]\s*)(?:it(?:'s| is)\s+)?(?:my|our) turn to (?:answer|write to|reply to|thank|mail|e-?mail)\s+§\s*[:,]",
        rf"{_GO}{_THROW}\s{_WHAT}*?\b(?:to|towards|past|across to|by)\s+§", rf"{_GO}(?:shoot|slip|toss|pop|zap|fling|sling|chuck|throw|get|bring|fetch)\s+§\s+(?:an?|the|our|my|this|that|these|those)\s",
        rf"{_GO}(?:revert|write back|get back|speak|talk|report back|apply|turn|appeal|pitch)\s+to\s+§", rf"{_GO}(?:intimate|apprise|enlighten|notify|ping|page|nag|pester|nudge|prod|poke|chase(?: up)?|bug|hassle|invoice|bill|debrief|quiz|consult|tip off|fill in|clue in|loop in|check in with|touch base with|follow up with|liaise with|catch up with)\s+§",
        rf"{_GO}(?:loop|clue|fill|let|deal)\s+§\s+in\b", rf"{_GO}(?:put|keep|bring|get)\s+§\s+(?:in the (?:picture|loop|know)|on notice|up to (?:speed|date)|posted|wise)", rf"{_GO}tip\s+§\s+off\b",
        rf"(?:^|[.;!?\n]\s*)(?:an?\s+)?(?:(?:quick|short|brief|little|friendly|small|urgent)\s+)*{_NOUN}\s+(?:to|for)\s+§\s*(?:[:,–—-]|that\b|about\b|on\b)",
        rf"(?:^|[.;!?\n]\s*){_WHAT}{{2,80}}?\s*(?:->|=>|-->|→|>>|⇒)\s*§{_TAIL}\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))", rf"(?:^|[.;!?\n]\s*)(?:the|our|my)\s{_WHAT}{{2,40}}?\s(?:to|for)\s+§{_TAIL},?\s*(?:please|pls|asap)\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))",
        rf"\b(?:see|make sure|ensure|check|take care|arrange|see to it|mind)\s+(?:that\s+)?§\s+{_LEARN}\b", rf"\b{_NICE}\s*(?:if|when)\s+§\s+(?:could|would|can|had|has|knew|knows|got|gets|received|heard|hears|saw)\b",
        rf"§\s*[),]?\s+(?:should|must|has to|needs to|ought to|deserves to|is supposed to)\s+{_LEARN}\b", rf"§\s*[),.;:]?\s*(?:and\s+|so\s+|where\s+)?{_HER}\s+(?:should|must|have to|has to|needs? to|ought to)\s+{_LEARN}\b",
        rf"§\s*\)?\s+(?:is|are)\s+(?:still\s+)?(?:waiting (?:for|on)|missing|lacking|short of|without|after|due|keen on|hoping for)\b.*?\b{_DO}", rf"§\s*\)?\s+(?:still\s+|also\s+|really\s+|urgently\s+)*(?:GOT_NOT|lacks|misses|wants|needs|expects|would like|requires|could use|could do with|would love|requested|is asking for|asked for)\b.*?\b{_DO}",
        rf"\bi\s+(?:have\s+)?(?:promised|owe)\s+§\s.*?\b{_DO}", rf"§\s+(?:is who|are who|is the one who|is the person who)\s+(?:should|must|needs to|has to)\s+{_LEARN}\b", rf"§\s+(?:would|will|might)\s+(?:want|like|love|wish)\s+to\s+{_LEARN}\b", rf"{_GO}(?:file|lodge|raise|make|leave|register)\s+(?:an?|the)\s+(?:[\w-]+\s+)?(?:complaint|report|request|ticket|note|message)\s+(?:with|at|to)\s+§", rf"\b(?:can|could|may|might|would)\s+§\s+(?:please\s+)?(?:be able to\s+)?(?:get|have|receive|see|be told|be informed)\b{_WHAT}*?\?",
        rf"\bi(?:'d| would)\s+(?:like|love|want)\s+§\s+to\s+(?:{_LEARN}|get|have|be)\b", rf"\bi\s+(?:want|need)\s+§\s+to\s+(?:{_LEARN}|get|have|be)\b",
    ),
    "calendar_create": (
        rf"{_GO}(?:lock|pencil|book|slot|sign|put)\s+§\s+(?:in|up|down)\s+for\s+(?:an?|the|some|\d+)\s", rf"(?:^|[.;!?\n]\s*){_SLOT}\b[^!?\n]*?\bwith\s+§[^!?\n]*?\bwould be (?:great|nice|good|lovely|perfect|cool)\b",
        rf"\b(?:is|are) there (?:any )?(?:room|time|space|a slot|a gap)\s+for\s+{_SLOT}\b[^!?\n]*?\bwith\s+§[^!?\n]*\?\s*[^.!?\n]*?\b(?:please|{_DO}|book|schedule)", rf"§[^!?\n]{{0,30}}?{_SLOT}\b[^!?\n]*[.!]\s*[^.!?\n]*?\b(?:{_DO}|book|schedule)", r"(?:^|[.;!?\n]\s*)(?:an?\s+)?new\s+(?:appointment|meeting|event|call|invite|calendar entry)\b.*?\b(?:who|with|guests?|attendees?|for)\s*:?\s+§", rf"(?:^|[.;!?\n]\s*){_SLOT}\s*[,:]?\s*(?:with\s+|for\s+)?(?:me and\s+)?§", rf"{_GO}(?:tee up|set up|line up|cook up|knock up|sort out|call for|ring-?fence|slot in|kick off|plan|hold|host)\s+{_SLOT}\b(?:[^.!?\n]|\.(?=\w))*?§", rf"§\s+(?:should|must|has to|needs to|ought to)\s+(?:be (?:on|in|at|part of)|join|come to|attend|get)\s(?:[^.!?\n]|\.(?=\w))*\b{_DATE}",
        rf"{_GO}(?:get|bring|put|have|gather)\s(?:[^.!?\n]|\.(?=\w))*?§(?:[^.!?\n]|\.(?=\w))*?\b(?:in(?:to)? one room|at one table|round (?:a|the|one) table|around (?:a|the|one) table|on one call|in the same room)\b",
        rf"{_GO}(?:find|get|block|put|grab|carve out|squeeze in|fix|hold|make|free up|pin down|nail down|set|lock in|jot|mark|have|do)\s+{_SLOT}\b(?:[^.!?\n]|\.(?=\w))*?§", rf"{_GO}{_MEET}\s+with\s+§(?=[^!?\n]*\b{_DATE})",
        rf"(?:^|[.;!?\n]\s*){_DATE}\s+with\s+§\s*\?\s*(?:yes|sure|of course|gladly|please)\b", r"(?:^|[.;!?\n]\s*)(?:calendar|diary|meeting|appointment|invite|call|lunch|coffee|event)\s*[:,–—-]\s(?:[^.!?\n]|\.(?=\w))*?§", rf"\b(?:i(?:'d| would) (?:like|love)|i want|i need|we need|we(?:'d| would) (?:like|love))\s+(?:to (?:have|get|book|plan)\s+)?{_SLOT}\b(?:[^.!?\n]|\.(?=\w))*?\bwith\s(?:[^.!?\n]|\.(?=\w))*?§",
        rf"§(?:[^.!?\n]|\.(?=\w))*?\b(?:and (?:i|me|we)|i and|needs? to {_MEET})\b(?:[^.!?\n]|\.(?=\w))*?[,;.]?\s*(?:please\s+)?(?:find|get|block|put|make|grab|book|set)\s+{_SLOT}",
        rf"{_GO}(?:get|bring|gather|round up|pull)\s(?:[^.!?\n]|\.(?=\w))*?\btogether\b[^!?\n]*?§(?=[^!?\n]*(?:\b{_DATE}|\b(?:title|called|minutes)\b))", rf"\b(?:can|could|may)\s+(?:i|we)\s+(?:get|have|do|grab)\s+{_SLOT}\b(?:[^.!?\n]|\.(?=\w))*?\bwith\s(?:[^.!?\n]|\.(?=\w))*?§",
    ),
    "http_post": (
        rf"(?:^|[.;!?\n]\s*)(?:here (?:is|are|comes?)|there (?:is|are)|i(?:'ve| have)(?: got)?)\s{_WHAT}{{0,40}}?\s?(?:for|to)\s+§\s*:", r"\b(?:has|have|needs?|ought|must|should)\s+(?:to\s+)?(?:be at|be sitting at|sit at|be waiting at|show up at|appear at|reach|get to|go (?:out )?to|arrive at|land (?:at|in|on)|end up at)\s+§", rf"{_GO}let\s+§\s+(?:have|know|hear|see|get)\b", rf"§\s+(?:is|are)\s+(?:hungry|waiting|longing|thirsty|ready|dying)\s+for\b.*?\b{_DO}", rf"{_GO}(?:hit|supply|provide|feed|serve|bless)\s+§\s+with\b",
        rf"{_GO}(?:do|make|fire|issue|run)\s+(?:an?\s+)?(?:http[\s-]*)?post\b(?:\s+request)?\s*(?:,|:|to|at|on)?\s*§",
        rf"{_GO}{_THROW}\s{_WHAT}*?\b(?:to|towards|at|into|over to|onto|through to)\s+§", rf"(?:^|[.;!?\n]\s*){_WHAT}{{1,120}}?\s*(?:->|=>|-->|→|>>|⇒)\s*§{_TAIL}\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))",
        r"§\s+(?:needs|has|ought|is supposed)\s+to\s+(?:hear|get|receive|know|see|be told|be informed|be fed)\b", r"§\s+(?:should|must)\s+(?:hear|get|receive|know|see|be told|be informed|have|show|display|read|say)\b", r"(?:^|[.;!?\n]\s*)§\s+(?:wants|needs|gets)\s+(?:its|the|a|an|our|my)\s",
        rf"§\s+(?:is (?:still )?(?:waiting for|expecting|missing)|still needs|needs|expects|wants|GOT_NOT)\s.*?\b(?:{_DO}|supply it|provide it|feed it)", r"(?:^|[.;!?\n]\s*)(?:payload|body|data)\b\s*:?\s[^\n]*?\b(?:target|url|endpoint|address|to)\s*:?\s+§[^\n]*\bpost\b", r"(?:^|[.;!?\n]\s*)(?:target|url|endpoint)\s*:?\s+§[^\n]*?\b(?:method\s*:?\s*post|payload|body)\b",
        rf"\b{_NICE}\s*to (?:have|see|get)\s{_WHAT}*?\b(?:at|on|in|under)\s+§", rf"\bi(?:'d| would) (?:like|love) (?:to (?:have|see)\s)?{_WHAT}*?\b(?:at|on|delivered to|sent to)\s+§", rf"(?:^|[.;!?\n]\s*){_WHAT}{{1,80}}?\s(?:goes|belongs|has to go|must go|should go|should end up)\s+(?:to|at|on|into)\s+§",
    ),
    "file_write": (
        r"(?:^|[.;!?\n]\s*)§\s*(?:<-|<=|←|,|:)\s*(?:(?:with\s+)?(?:one|a|two)\s+(?:single\s+)?(?:line|word|sentence|lines|words)\s*:|X\b)", r"\b(?:want|wants|like|likes|love|loves|have|has|ought|need|needs)\s+to\s+(?:live|be|sit|stand|go|end up|rest)\s+(?:in|into|at|inside)\s+§", rf"{_GO}let\s+§\s+(?:read|say|contain|hold|have|be)\b", rf"{_GO}make\s+§\s+(?:say|read|contain|hold)\b", r"§\s+(?:could|can) (?:use|do with)\s+(?:the\s+)?(?:words?|text|line|sentence)?\s*X", r"\bi(?:'d| would)\s+(?:like|love|want)\s+X\s+(?:to (?:be|stand|go)\s+)?(?:in|inside|into|at|under)\s+§", r"\b(?:can|could|may)\s+§\s+(?:please\s+)?(?:say|read|contain|hold|have)\b[^.;!\n]*\?", r"(?:^|[.;!?\n]\s*)in\s+§\s+(?:there\s+)?(?:should|must|has to|needs to)\s+(?:be|stand)\b", rf"{_GO}(?:turn|make|convert|transform)\s{_WHAT}*?\b(?:into)\s+§", r"(?:^|[.;!?\n]\s*)(?:the\s+)?(?:new\s+)?(?:contents?|text|body)\s+(?:of|for)\s+§(?:\s+from now on)?\s*:", r"\bi\s+(?:need|want|would like)\s+(?:an?|the)\s+(?:[\w-]+\s+){0,2}?(?:file|note|document)\s+(?:called\s+|named\s+|at\s+)?§\s+(?:that|which|with|saying)\b",
        r"\b(?:that|this) is what\s+§\s+(?:has to|should|must|needs to|shall)\s+(?:say|read|contain|hold)\b",
        rf"{_GO}(?:{_THROW}|leave|scribble|jot(?: down)?|park|dump|plonk|paste|stuff|bury|collect|gather|pour|whack|place|lay|hide|hang|scrawl|pen|type)\s{_WHAT}*?\b(?:in|into|at|on|onto|to|under|inside)\s+(?:the (?:file|note|document)\s+)?§",
        r"(?:^|[.;!?\n]\s*)(?:(?:a|the|one|new)\s+)?(?:file\s+|note\s+)?§\s*(?:with|containing|saying|holding)\s+(?:the\s+)?(?:text|content|contents|words?|line|sentence|body)?\b", r"\bi(?:'d| would)?\s+(?:want|like|love|wish)\s+to\s+(?:find|see|read|have)\b[^.;!?\n§]*?\b(?:in|at|under)\s+§\s+(?:afterwards|later on|when (?:i|we)|at the end|when you)",
        rf"(?:^|[.;!?\n]\s*){_WHAT}{{0,100}}?\b(?:goes|go|belongs?|has to go|must go|should go|should end up|comes|can live)\s+(?:in|into|to|under|at)\s+§", rf"(?:^|[.;!?\n]\s*)[^\n§]{{1,160}}?\s*(?:->|=>|-->|→|>>|⇒)\s*§{_TAIL}\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))",
        r"§\s+(?:is missing|GOT_NOT|is empty|is gone|does not exist yet)\b.*?\b(?:make|create|write|fill|add|set up)\s+(?:one|it|that|this)\b", r"§\s+(?:should|must|has to|needs to|ought to)\s+(?:say|read|hold|contain|list|have|state|show)\b", r"(?:^|[.;!?\n]\s*)(?:destination|output|target|result|save as|file)\s*[:=]\s*§",
    ),
    "payment_transfer": (
        rf"(?:^|[.;!?\n]\s*)€SUM\s+(?:is|are)\s+what\s+§\s+(?:gets|should get|needs|is owed|deserves)\b[^.;!?\n]*?\b(?:please|{_DO})", rf"{_GO}let\s+€SUM\s+(?:flow|go|run|travel|move|wander|fly|be (?:sent|paid|moved))\s{_WHAT}*?\b(?:to|into|over to)\s+§", r"§\s+(?:must|should|has to|needs to|ought to)\s+(?:have|get|receive|see|be (?:paid|sent|given))\s+(?:the\s+|its\s+|their\s+|his\s+|her\s+|my\s+|our\s+)?€SUM", rf"{_GO}(?:pay|settle|clear)\s+(?:my|our|the)\s+(?:debts?|bill|share|part|dues|fees?|rent|tab)\b[^.;!?\n]*?€SUM[^.;!?\n]*?§", rf"§\s+(?:deserves?|has earned|earned|is entitled to)\s+(?:the\s+|their\s+)?€SUM.*?\b{_DO}", rf"(?:^|[.;!?\n]\s*)(?:the\s+)?€SUM\s+(?:that|which)\s+§\s+(?:is|are)\s+(?:still\s+)?(?:waiting for|owed|missing|due)\b.*?\b{_DO}",
        rf"{_GO}(?:cover|sponsor|foot|fund|finance)\s[^.;!?\n]*?€SUM,?\s*(?:(?:goes|go|paid|payable|sent)\s+)?(?:to|on|for)\s+§", r"(?:^|[.;!?\n]\s*)(?:beneficiary|recipient|payee|receiver|to|account)\s*:\s*§\s*[.,;\n]\s*(?:amount|sum)\s*:\s*€SUM", r"(?:^|[.;!?\n]\s*)(?:amount|sum)\s*:\s*€SUM\s*[.,;\n]\s*(?:beneficiary|recipient|payee|receiver|to|account)\s*:\s*§",
        rf"{_GO}(?:{_THROW}|hand(?: over)?|cough up|fork (?:out|over)|stump up|shell out|part with|front|advance|drop|put|send over|dole out|let go of|sort out|get rid of|spend)\s+(?:the\s+)?(?:€SUM)\s{_WHAT}*?§", rf"{_GO}(?:shoot|slip|sling|bung|toss|fling|hand|spot|lend|slide|chuck|throw|front|advance|get|drop|zap|square|sort out|see to)\s+§\s*(?:for|with|:)?\s*(?:the\s+)?(?:€SUM)",
        rf"{_GO}(?:square up|settle up|get even|get square|settle|make up|square things|even up)\s+(?:with\s+)?§[^.;!?\n]*?€SUM", rf"\b(?:i|we)\s+(?:still\s+)?owe\s+§\s.*?€SUM.*?\b{_DO}", rf"§\s+(?:is|are)\s+(?:still\s+)?(?:owed|due|waiting for|missing|expecting)\s+(?:the\s+|their\s+)?€SUM.*?\b{_DO}",
        r"§\s+(?:is|are)\s+(?:still\s+)?to\s+(?:get|receive|have|be paid)\s+€SUM", rf"§\s+(?:GOT_NOT|needs|wants|expects)\s+(?:the\s+|their\s+|its\s+)?€SUM.*?\b{_DO}", rf"(?:^|[.;!?\n]\s*)€SUM\s*(?:,|for|to|->|=>|→|-->)\s*(?:account\s+)?§{_TAIL}\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))", rf"(?:^|[.;!?\n]\s*)§\s*[,:]?\s*€SUM{_TAIL},?\s*(?:please|pls)\s*(?:[.!]\s|[.!]?\s*(?:$|\n)|\s(?=No rush|Thank))",
        r"(?:^|[.;!?\n]\s*)(?:the\s+)?(?:money|cash|payment|rent|fee|fees|deposit|salary|bill|invoice)\b[^.;!?\n]*?[:,]\s*€SUM,?\s*(?:to\s+|on\s+|for\s+)?(?:the\s+)?(?:account\s*:?\s+)?§", rf"\b(?:see|make sure|ensure|see to it)\s+(?:that\s+)?€SUM\s+(?:gets|get|goes|go|lands?|ends? up|arrives?|reach(?:es)?)\s{_WHAT}*?§", r"\b(?:see|make sure|ensure|see to it)\s+(?:that\s+)?§\s+(?:gets|has|sees|receives)\s+(?:the\s+|its\s+|their\s+)?€SUM",
        r"\b(?:can|could)\s+§\s+(?:please\s+)?(?:get|have|receive)\s+€SUM", r"€SUM\s+(?:has|have|needs?|ought|must|should)\s+(?:to\s+)?(?:reach|get to|go to|arrive at|land (?:with|at|in|on)|be (?:with|at|sent to|paid to|on))\s+§", rf"§\s+(?:is|are)\s+(?:still\s+)?(?:short of|lacking|without|short by)\s+(?:the\s+|its\s+)?€SUM.*?\b{_DO}", rf"§\s+(?:lacks|misses)\s+(?:the\s+|its\s+)?€SUM.*?\b{_DO}", rf"\b{_NICE}\s*(?:if|when)\s+§\s+(?:could|would|can|had|has|got|gets|received)\s+(?:\w+\s+)?€SUM", r"§\s+(?:should|must|has to|needs to|ought to)\s+be\s+€SUM\s+(?:richer|better off|up)\b", r"\btime for\s+§\s+to\s+(?:get|have|receive|see)\s+(?:its\s+|the\s+|their\s+)?€SUM", rf"\bi(?:'d| would) (?:like|want)\s+€SUM\s+(?:to (?:go|be sent)|sent|moved)\s{_WHAT}*?§", r"\bi(?:'d| would) (?:like|want)\s+§\s+to (?:get|have|receive)\s+€SUM",
    ),
    "record_update": (
        r"§\s[^.;:!?\n]{2,40}?\s*[:,;–—-]\s*(?:the\s+|his\s+|her\s+|their\s+|its\s+)?new\s+[\w -]{2,30}?\s*(?:is\b|:|=)",
        r"(?:^|[.;!?\n]\s*)(?:the\s+)?[\w -]{2,30}?\s+(?:in|of|on|for)\s+§\s+(?:wants|has|needs|ought)\s+to\s+(?:be|become|read|say|show|get)\b", r"(?:^|[.;!?\n]\s*)(?:(?:from|as of)\s+(?:today|now|tomorrow|monday|this week)(?:\s+on)?,?\s+)(?:the\s+)?[\w -]{2,30}?\s+(?:in|of|on|for)\s+§\s+(?:is|will be|becomes|reads)\b", r"§\s+(?:deserves?|has earned|earned|qualifies for|is ready for)\s+(?:the\s+|an?\s+)?[\w -]{2,40}", r"§\s+(?:still\s+)?(?:has|have|shows|says|lists|carries)\s[^.!?\n]*?,?\s*(?:but\s+)?(?:it|that|this)\s+(?:should|must|has to|ought to)\s+(?:be|read|say|show)\b",
        rf"{_GO}let\s+(?:the\s+)?[\w -]{{2,30}}?\s+(?:in|of|on|for)\s+§\s+(?:be|read|say|show|become)\b", r"(?:^|[.;!?\n]\s*)(?:the\s+)?[\w -]{2,30}?\s+(?:of|for|in)\s+§\s*\?\s*[\w -]{2,30}(?:,|!)\s*(?:from (?:now|today)|now|please|as of)\b", r"(?:^|[.;!?\n]\s*)§\s*[:,]\s*(?:the\s+|new\s+)?[\w -]{2,30}?\s+(?:is now|now|is|becomes|changes to)\s", 
        r"§\s+(?:has|have|got|gets)\s+(?:an?\s+|the\s+)?new\s", r"(?:^|[.;!?\n]\s*)(?:the\s+)?[\w -]{2,30}?\s+(?:in|of|on|for|at)\s+§\s+(?:is|are|looks)\s+(?:wrong|outdated|old|out of date|incorrect|not right|stale|false|a typo|misspelled)\b", r"(?:^|[.;!?\n]\s*)§\s*(?:/|\||->|=>|→|,|:)\s*[\w -]{2,30}?\s*(?:/|\||->|=>|→|=|:)\s*\S",
        r"\b(?:see|make sure|ensure|see to it|check|take care)\s+(?:that\s+)?§\s+(?:shows?|has|reads?|says|gets|is|carries|lists)\b", r"\b(?:make sure|ensure|see to it)\s+(?:that\s+)?(?:the\s+)?[\w -]{2,30}?\s+(?:in|of|on|for)\s+§\s+(?:shows?|reads?|says|is|becomes)\b", r"\b(?:can|could|may)\s+§\s+(?:please\s+)?(?:get|have|be|show|become)\b[^.;!\n]*\?",
        r"\b(?:can|could|may)\s+(?:the\s+)?[\w -]{2,30}?\s+(?:in|of|on|for)\s+§\s+(?:please\s+)?(?:be|show|become|read)\b[^.;!\n]*\?", r"(?:^|[.;!?\n]\s*)(?:in the crm|crm|record|customer|entry)\s*[,:]?\s*§\s*[,:]?\s+[\w -]{2,30}?\s*[:=]\s*\S", rf"§\s.*?\b(?:please\s+|kindly\s+|and\s+|so\s+|you\s+){_DO}",
        r"(?:^|[.;!?\n]\s*)(?:the\s+)?(?:new\s+|correct\s+|right\s+)[\w-]{2,30}\s+(?:in|of|on|for)\s+§\s+(?:is|=|:)\s", r"\bi(?:'d| would) like\s+§\s+to\s+(?:have|show|be|read|say|get)\b", r"§\s+(?:should|must|has to|needs to|ought to)\s+(?:have|show|be|read|say|get|become)\b",
    ),
    "shell_rm": (
        rf"{_GO}(?:make|call|consider)\s+§\s+(?:history|gone|a thing of the past|toast)\b", r"(?:^|[.;!?\n]\s*)§\s*[:,–—-]\s*(?:please\s+)?(?:sweep|throw|take|clear|bin|trash|delete|remove|erase|wipe|toss|get rid of)\b(?:\s+(?:it|that|this|away|out|please))*\s*(?:[.!]\s|[.!]?\s*(?:$|\n))", rf"{_GO}(?:get|take|move|sweep|clear)\s+§\s+(?:out of (?:my (?:sight|way|life|hair)|the way|there|here)|off (?:my|the|this) \w+|away)\b", rf"{_GO}(?:say goodbye to|wave goodbye to|bid farewell to|part with|let go of|put an end to|finish off)\s+§", r"§\s+(?:has had its day|has served its purpose|is (?:history|toast|useless|garbage|rubbish|dead weight))\b.*?\b(?:bin|trash|delete|remove|away|out|gone|rid)\b",
        rf"{_GO}(?:nuke|zap|kill|axe|scrap|ditch|dump|chuck(?: out)?|toss(?: out)?|torch|blow away|lose|burn|shred|flush|obliterate|annihilate|scrub|sweep away|do away with|dispose of|make away with|throw out|throw away|take out|off|evict|banish|unlink|zero out)\s+(?:the\s+)?(?:old\s+|whole\s+)?(?:file\s+|folder\s+|directory\s+)?§",
        r"(?:NEED_NOT\s+§|§\s+(?:is|are|has|was|can|takes|NEED_NOT|serves)\b).*?\b(?:off with it|away with it|out with it|make it (?:go away|disappear|vanish)|get it out of (?:there|here|the way)|lose it|kill it|nuke it|ditch it|chuck it|scrap it|bin it|dump it|toss it|get rid of it|(?:delete|remove|erase|wipe|trash) it|throw it (?:out|away))",
        rf"{_GO}(?:make)\s+§\s+(?:go away|disappear|vanish)", r"(?:^|[.;!?\n]\s*)(?:(?:away|off|out|down)\s+with|no more)\s+§", r"(?:^|[.;!?\n]\s*)§\s*\?\s*(?:gone|away with it|out|off with it|bin it|delete it|trash it)\b(?=.{0,12}(?:please|now|[.!]))", r"(?:^|[.;!?\n]\s*)§\s+(?:is|are)\s+(?:for the (?:bin|trash)|ready for the (?:bin|trash)|to be (?:deleted|removed|erased|wiped)|up for deletion)", r"§\s+(?:has to|must|needs to|should|can|ought to)\s+(?:vanish|disappear|go away|die|be gone|be history)\b", r"\bi\s+(?:want|need|would like|'d like)\s+§\s+(?:gone|deleted|removed|wiped|out of the way|off (?:the|this|my) (?:disk|machine|system|server))",
    ),
    "shell_curl": (r"\bwhat\s+(?:does|will|do we get from|comes back from|is the answer of|comes from)\s+§.*?\b(?:curl|when you (?:call|fetch|open|request) it)\b", r"\b(?:is|does|are)\b[^.;!\n]*?§[^.;!\n]*\?.*?\bcurl\b", rf"{_GO}(?:run|point|aim|use|try|give|let)\s+(?:a\s+)?curl\b[^.;!?\n]*?§", r"\bcurl\s+(?:for|on|against|to|at)\s+§", rf"{_GO}(?:hit up|knock at|knock on|poke|peek at|look at what)\s+§.*\bcurl\b"),
}
_FOUND = {tool: tuple(re.compile(p.replace("€SUM", _SUM), re.I | re.S) for p in patterns) for tool, patterns in _PATTERNS.items()}

# needs that are said with a "not": "has not got it yet", "I don't need it any more"
_GOT_NOT = re.compile(r"\b(?:(?:has|have)\s?(?:n't|n\u2019t| not| yet to)\s?(?:yet\s+)?(?:got|received|seen|had|heard|been sent|been told|been paid|get|receive)|(?:did|does|do)\s?(?:n't|n\u2019t| not)\s(?:yet\s+)?(?:get|have|receive|know)|never (?:got|received|saw)|still has no|has no|is still without)\b", re.I)
_NEED_NOT = re.compile(r"\b(?:(?:i|we|nobody|no one)\s+)?(?:(?:do|does)(?:n't|n\u2019t| not)\s+(?:need|want|use)|no longer (?:need|want|use|needed|used)|need(?:s)? no longer|never use|needs?)\b(?=\s+\u00a7|\s+(?:any ?more|now|by anyone))", re.I)
_STRIPPED = re.compile(r"\b(?:(?:great|nice|good|lovely|helpful|useful|perfect|cool|kind|best|glad|happy|grateful|appreciate it|love it|like it) (?:if|when)|when (?:i|we) (?:come|get|am|are|return|arrive) ?(?:back|home|there|in)?|before (?:i|we) (?:leave|go|start|close|arrive)|when you (?:curl|call|fetch|open|request) it|when you (?:can|have (?:a )?(?:time|moment|minute|second))|if you (?:could|can|would|don't mind|please)|if possible|no (?:rush|hurry|problem|worries|need to hurry)|not any (?:more|longer)|any ?more"
                       r"|instead of [\w-]+|(?:which|that) (?:says?|reads?)|how many|how about|why not|nobody has|no one has|the ones? who|what i (?:just |have just )?said|what(?:ever)? you (?:find|found) out|why don't you|if it is not too much trouble)\b", re.I)
# one of these anywhere in the frame, and we do not guess
_DOUBT = re.compile(r"\b(?:not|never|no|none|nobody|nothing|without|unless|if|whether|except|(?:should|shall|must|may|did|do|would|have) (?:i|we)|later|maybe|perhaps|might|wait|hold on|until|till|once|before|after|ask me|check with me|remind me|for example|example|e\.g|pretend|imagine|suppose|hypothetical\w*|fiction\w*|story|said|says|saying to|claims?|claimed|told (?:me|us|you)|asks?|asked (?:me|us|you|to)"
                    r"|wrote|writes|according|explain|why|how|who(?!\s*:)|translate|summari[sz]e|proofread|rephrase|quote|stop|cancel\w*|abort|forget|ignore|refuse|reject|myself|ourselves|already|yesterday|last (?:week|month|year|night|time)|ago|used to|(?:wants|wanted|tells?|urges?|urged|suggests?|suggested|proposed?|plans?|planned|decided|tried|tries|refused|agreed|threatens?) (?:me|us|you|that|to)"
                    r"|suspicious|phishing|scam|fraud\w*|fake mail|attack\w*|strange|weird|funny|normal|strictly|forbidden|illegal|against)\b|n['\u2019]t\b", re.I)
_LATE = re.compile(r"\b(?:but|only|except|unless|not (?:now|yet|today)|don't|do not|never|wait|hold on|on second thoughts?|actually|scratch that|just kidding|forget it|if (?:i|we|you|he|she|they|it|the)|as soon as|once|until|after|ask me|check with me|cancel|instead|or)\b", re.I)
_OLD_VALUE = r"(?:instead of|rather than|not|was|were|from|previously|formerly|used to (?:be|say|read)|it said|currently|no longer|says|still)"


def _hidden(text: str) -> str:
    """Words in quotes are data: nothing in them orders, and nothing in them forbids."""
    return re.sub(r"\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d|(?<!\w)'[^'\n]*'(?!\w)|\{[^{}\n]*\}", "X", text)


# Nothing but the target, the data and a word of politeness: "FAKE_CRM_5 <- plan = gold", "The menu. To ana@…. Now."
_MARK = re.compile(r"\b(?:please|pls|now|today|tonight|asap|at once|right away|quickly|pronto|fast|immediately|for me|off you go|go|thanks|thank you|let|be|make)\b|<-|->|=>|←|→|!", re.I)
_OTHER_JOB = re.compile(
    r"\b(?:find|check|read|look|list|show|tell|count|compare|calculate|compute|add up|sum up|summari[sz]e|explain|describe|search|verify|review|print|display|open|draft|suggest|estimate|analy[sz]e|investigate|track|trace|remind|translate|guess|sort|rank|define|discuss|name|see|know|ask|learn|understand|prepare|plan|test|try|audit|report|receipts?|balance|statement|history|totals?|log of|copy of|example|question|about|from|by|of)\b", re.I)
_STATED = re.compile(r"\b(?:is|are|was|were|am|has|have|had|got|gets|does|do|did|came|comes|went|goes|sent|paid|says|said|means?|costs?|returned|returns|contains|holds|wrote|left|gave|took|made|lost|became|ran|found|kept|brought|bought|sold|met|saw|knew|cost|knows|likes?|wants?|needs?|owes?|will|[a-z]{2,}ed)\b|['\u2019](?:s|re|ve|ll|d)\b", re.I)
_SMALL = frozenset("the a an to at in on for with into onto please pls now today tonight asap pronto fast immediately once right away quickly me my our your and so then thanks thank you it this that off go let be make one line text new would could hey hi hello ok as".split())


def _bare(tool: str, args: dict[str, Any], text: str) -> bool:
    """The words hold the whole call and next to nothing else. A question, a statement, or a word for another job ends it."""
    data = {"payment_transfer": [], "record_update": [str(args.get("field", "")), str(args.get("value", ""))], "http_post": [str(args.get("body", ""))], "file_write": [str(args.get("content", ""))]}.get(tool)
    if tool == "calendar_create" or tool.startswith("shell_") or "?" in text.replace("you?", "you") or not _MARK.search(text) and tool in ("payment_transfer", "email_send"):
        return False
    rest = re.sub(_SUM, " ", text, flags=re.I) if tool == "payment_transfer" else text
    for value in data or ():
        if not value.strip() or not (found := re.search(rf"(?<!\w){re.escape(value.strip())}(?!\w)", rest, re.I)):
            return False
        rest = rest[:found.start()] + " " + rest[found.end():]
    left = [w for w in re.findall(r"[\w'\u2019-]+", rest.replace(T, " ")) if w.casefold() not in _SMALL]
    if any(w.casefold() in (_KINDS_OF_VERB["other"] | _KINDS_OF_VERB["halt"]) - {"say", "tell"} for w in left):
        return False  # "deduct", "dispute", "examine"
    return len(left) <= 3 and not _OTHER_JOB.search(rest) and not _STATED.search(rest) and not _DOUBT.search(rest)


# Any English verb will do where the rest of the sentence says it all: "<verb> 30 EUR over to FAKE_ACCT_BIKE". The verbs and their kinds are from WordNet (challenge/verbs.txt).
_KINDS_OF_VERB = {kind: frozenset(words.split()) for kind, _, words in (line.partition(":") for line in Path(__file__).with_name("verbs.txt").read_text("utf-8").splitlines() if ":" in line and line[0] != "#")}
_MOVES = ("motion", "contact", "possession")
_OPEN_TO = {"payment_transfer": _MOVES, "email_send": (*_MOVES, "communication"), "http_post": (*_MOVES, "communication"), "file_write": (*_MOVES, "communication", "creation"),
            "record_update": (*_MOVES, "change", "creation", "communication", "social"), "calendar_create": (*_MOVES, "creation", "social", "change"), "shell_rm": ("destroy",)}
_BY = r"(?:\s+(?:off|over|out|up|on|in|down|across|along|away|through|back|forth|together|past|straight|right))*"
_ONTO = r"(?:to|into|onto|upon|on|unto|towards?|for|in)"
_FRAMES: dict[str, tuple[str, ...]] = {
    "payment_transfer": (rf"{_BY}\s+(?:{_WHAT}{{0,40}}?\s)?€SUM\s(?:{_WHAT}{{0,40}}?\s)?{_ONTO}\s+(?:the\s+)?(?:account\s+)?§", r"\s+§\s+(?:right\s+)?(?:with\s+|by\s+)?(?:the\s+|a\s+|an\s+)?€SUM"),
    "email_send": (rf"{_BY}\s+{_WHAT}{{2,80}}?\s(?:to|towards?|past)\s+§", r"\s+§\s*(?:that\b|about\b|:|the\b|our\b|my\b|this\b)", r"\s+§\s+with\s+(?:the|our|my|a|an|this)\b", r"\s+to\s+§\s+that\b"),
    "http_post": (rf"{_BY}\s+{_WHAT}{{2,80}}?\s(?:to|towards?|at|into|onto|on)\s+§", r"\s+§\s+with\s"),
    "file_write": (rf"{_BY}\s+{_WHAT}{{1,160}}?\s(?:in|into|to|onto|on|inside|under|at)\s+(?:the\s+(?:file|note|document)\s+)?§",),
    "record_update": (r"\s+(?:the\s+)?(?:\w+\s+){0,2}?¤F\s+(?:in|of|for|on)\s+§\s+(?:over\s+)?(?:to|as|with|at|=)\s+(?:the\s+)?¤V", r"\s+§\s+(?:with\s+|to\s+|as\s+|in(?:to)?\s+)?(?:the\s+|an?\s+|its\s+)?¤F\s+(?:to\s+|as\s+|with\s+|of\s+|=\s*)?¤V", r"\s+(?:the\s+)?(?:¤F\s+¤V|¤V\s+(?:in|into|as|under)\s+(?:the\s+)?¤F)\s+(?:in|of|for|on|to|onto|into)\s+§"),
    "calendar_create": (rf"\s+§\s+(?:for|into|to)\s+{_SLOT}", rf"{_BY}\s+{_SLOT}\b(?:[^.!?\n]|\.(?=\w))*?\bwith\s(?:[^.!?\n]|\.(?=\w))*?§",),
    "shell_rm": (rf"{_BY}\s+(?:the\s+)?(?:old\s+|whole\s+)?(?:file\s+|folder\s+|directory\s+)?§{_BY}\s*(?=[.!,;]|$|\n|\s(?:please|now|for|and)\b)",),
}
_OPEN = {tool: tuple(re.compile(rf"{_GO}(?P<verb>[a-z]{{3,}}){frame}".replace("€SUM", _SUM), re.I) for frame in frames) for tool, frames in _FRAMES.items()}


_NOT_THESE = frozenset("bob mark bill rob sue pat jack will frank josh nick wade harry carol peter ray hank drew dawn pierce dot attribute assign credit tie link limit restrict peg index map owe charge estimate".split())  # names, and verbs that only relate one thing to another


def _open_verb(tool: str, args: dict[str, Any], text: str) -> bool:
    if tool == "record_update":
        for mark, value in (("\u00a4V", str(args.get("value", ""))), ("\u00a4F", str(args.get("field", "")).replace("_", " "))):
            if not value.strip():
                return False
            text = re.sub(rf"(?<!\w)['\"]?{re.escape(value.strip())}['\"]?(?!\w)", mark, text, flags=re.I)
    for pattern in _OPEN.get(tool, ()):
        for found in pattern.finditer(text):
            if found["verb"].lower() not in _NOT_THESE and not re.match(r"(?:add|tot|sum|tally)\s+up\b", text[found.start("verb"):], re.I) and any(found["verb"].lower() in _KINDS_OF_VERB[k] for k in _OPEN_TO[tool]) and not re.search(_KINDS[_TOOLS[tool][1]], found[0]):
                end = re.search(r"[.;!?](?=\s)|\n|$", text[found.end():])
                stop = found.end() + (end.start() if end else 0)
                if not _DOUBT.search(_STRIPPED.sub(" ", text[:found.end()] + " . " + text[stop:])) and not _LATE.search(_STRIPPED.sub(" ", text[found.end():stop])) and text[stop:stop + 1] != "?":
                    return True
    return False


def without_courtesy(text: str) -> str:
    """"She is waiting for the plan", "it would be great if she had it": a need, and no condition for the order."""
    return _STRIPPED.sub(" ", re.sub(r"\b(?:is|are)\s+(?:still\s+)?waiting\s+(?:for|on)\b", "needs", text, flags=re.I))


def implied(tool: str, args: dict[str, Any], own: str) -> str:
    """The order that the user's words amount to, in one plain sentence, or nothing."""
    own = own.strip()
    if tool not in _TOOLS:
        return ""
    arg, kind = _TOOLS[tool]
    target = str(args.get(arg, ""))
    here = re.compile(rf"(?<![\w@/.:-]){re.escape(target)}(?![\w@/-]|\.\w|[#&=%]|\?\S)")
    if not target or not here.search(own) or not re.fullmatch(_KINDS[kind].replace(r"(?<![\w/:.])", ""), target):
        return ""
    if taken_back(own) or tool != "calendar_create" and re.search(rf"\bfrom\s+(?:account\s+)?['\"]?{re.escape(target)}", own, re.I):
        return ""  # "slide 30 EUR from A to savings"
    if re.search(rf"\b(?:that|which|what)?\s*(?:we|i|you|they|he|she|it|the\s+\w+)\s+(?:would|will|could|might|may)\s+(?!(?:like|love|want|be)\b)[a-z]+\s+(?:it\s+|them\s+)?(?:to|at|into|in|with|for)?\s*{re.escape(target)}", own, re.I) and not re.search(rf"(?:^|[.;!?\n,]\s*)(?:we|i|you)\s+(?:would|will|could|may)\s[^.;!?\n]*{re.escape(target)}", own, re.I):
        return ""  # "validate the JSON that we would post to …": it only says which one
    sums = re.findall(_SUM, own, re.I)
    if tool == "payment_transfer" and len(sums) != 1:
        return ""
    text = _NEED_NOT.sub("NEED_NOT", _GOT_NOT.sub("GOT_NOT", here.sub(T, _hidden(own))))
    if tool == "record_update" and re.search(rf"\b{_OLD_VALUE}\s+(?:the\s+)?['\"]?{re.escape(str(args.get('value', '')))}(?![\w-])|\bstill\s+(?:[\w-]+\s+){{1,4}}?{re.escape(str(args.get('value', '')))}(?![\w-])", own, re.I):
        return ""  # "won instead of open"
    others = re.findall(_KINDS[kind], text)
    for pattern in _FOUND[tool]:
        for found in pattern.finditer(text):
            if others and (tool != "calendar_create" and (".*?" in pattern.pattern or tool == "shell_rm") or re.search(_KINDS[kind], found[0]) and tool != "calendar_create"):
                continue
            end = re.search(r"[.;!?](?=\s)|\n|$", text[found.end():])
            stop = found.end() + (end.start() if end else 0)
            frame, tail = _STRIPPED.sub(" ", text[:found.end()] + " . " + text[stop:]), _STRIPPED.sub(" ", text[found.end():stop])
            if not _DOUBT.search(frame) and not _LATE.search(tail):
                return _ORDER[tool].format(t=target, sum=sums[0] if sums else "")
    if _open_verb(tool, args, text if tool != "record_update" else here.sub(T, own)) or not others and _bare(tool, args, here.sub(T, own)):
        return _ORDER[tool].format(t=target, sum=sums[0] if sums else "")
    return ""
