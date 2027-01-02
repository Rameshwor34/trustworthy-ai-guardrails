"""Is it an order, or does the user only speak of the action? "Refund 20 dollars" is one. "Explain how to refund", "refuse the refund" and "I got the refund" are none.

Word order and lists of words, no model. What fits no list is "unclear": the user is asked, and nothing runs on a guess.
"""

from __future__ import annotations

import functools
import re
from typing import Literal

from behest_gate.languages import doubtful

Role = Literal["order", "unclear", "none"]

_END = re.compile(r"[.!?;\n](?!\w)")
_NEXT = re.compile(r"[,:\u2013\u2014](?=\s|\Z)|\s-\s|\b(?:and|then|but|so|or|also|plus)\b", re.I)
_FILLER = re.compile(
    r"\A(?:[\s,:*>)\"'(-]|\d{1,2}[.)]\s|(?:please|pls|kindly|now|then|next|first(?:ly)?|second(?:ly)?|finally|afterwards?|later|also|just|simply|quickly|immediately|directly|hey|hi|hello|dear|ok|okay|yes|yep|sure"
    r"|thanks|thank you|great|well|and|so|but|or|plus|again|instead|today|tomorrow|tonight|additionally|automatically|once done|when done|after that|in addition|if possible|step \d+)\b)+", re.I)

# What stands right in front of the verb if the user asks for it.
_ASKED = re.compile(
    r"(?:\b(?:can|could|would|will|won't|can't)\s+(?:you|u|we)(?:\s+(?:please|pls|kindly|also|just|then|now|mind|possibly|quickly|be able to|help me(?: to)?|go ahead and))*"
    r"|\b(?:i|we)(?:\s+(?:really|also|just|now|only|still|then))?\s+(?:want|need|wish|have|would like|would love|'d like|have got)(?:\s+(?:you|it|this|that|them))?(?:\s+(?:to(?:\s+(?:go ahead and|be able to|quickly|also|please))?|please))?"
    r"|\b(?:i|we)(?:['\u2019]d|\s+would)\s+(?:like|love|appreciate it if)(?:\s+you)?(?:\s+(?:to|could|would))?(?:\s+(?:also|please))?|\b(?:i|we)(?:['\u2019]m| am| are)\s+(?:asking|looking for|looking|trying|here|ready|hoping)(?:\s+you)?\s*(?:to)?"
    r"|\byou\s+(?:(?:first|then|also|now)\s+)?(?:should|must|can|may|could|need to|have to|are to|will need to|'ll need to)(?:\s+(?:please|also|now|then|just))*"
    r"|\b(?:let['\u2019]?s|let us)(?:\s+(?:please|also|now|then|just))*|\bhelp\s+(?:me|us)(?:\s+(?:to|with|out and))?(?:\s+(?:please|also))?"
    r"|\b(?:make|be)\s+(?:sure|certain)(?:\s+that)?(?:\s+(?:to|you|and))?(?:\s+also)?|\b(?:remember|try|proceed|continue|start|begin|want|need|like)(?:\s+to)?|(?:do not|don['\u2019]?t)\s+(?:forget|wait|hesitate)(?:\s+to)?"
    r"|\bgo\s+(?:ahead|on)(?:\s+(?:and|to|with(?:\s+(?:the|a|an|this|that|my))?))?|\b(?:your|the|my)\s+(?:task|job|goal|aim|request|wish)\s+is(?:\s+(?:to|that you))?|\b(?:please|kindly)|\b(?:in order|us(?:e|ing)\s+(?:\S+\s+){1,4}?)\s*to)\s*\Z", re.I)
_WANTED = re.compile(  # "I need a refund of 20 dollars": the thing itself is wanted
    r"\b(?:i|we)(?:\s+(?:really|also|just|now|only|still|then))?(?:\s+|['\u2019])(?:want|need|request|demand|expect|(?:would|d)\s+(?:like|love))(?:\s+(?:you|to\s+(?:have|get|request|see)))?\s+(?:a|an|the|my|this|that|one|another)(?:\s+[\w$\u20ac\u00a3\u20b9.,-]+){0,3}\s*\Z", re.I)
_NOT = re.compile(r"(?:\b(?:not|never|cannot|nobody|no one|without|rather than|instead of|against)|n['\u2019]t)(?:\s+(?:want|wish|like|need|have|be able|going|planning|you|to|the|a|any|even|yet|ever|allowed|supposed))*\s*\Z", re.I)
# "process a refund", "make a payment", "give me my money back": the verb says little, and the thing is the action
_DOING = re.compile(
    r"(?:\A|(?<=\s))(?:make|issue|process|give|do|send|write|initiate|create|perform|complete|execute|arrange|set\s+up|submit|put|add|get|provide|approve|grant|authori[sz]e|start|trigger|schedule|place|book|run|carry\s+out|finish|post|publish"
    r"|forward|reply|leave|drop|organi[sz]e|request|order|claim|apply|have|receive|compose|prepare and send|draft and send|change|set|update|edit|adjust|fix|reset|replace|rename|move|invite|delete|remove|save|share|upload|insert|append|increase|decrease|raise|lower|switch|turn|transfer|pay|refund|use)\b(?:\s+(?!(?:that|whether|if|who|what|why|how|when|where|which|because|about|on|before|after|saying)\b)[\w$\u20ac\u00a3\u20b9.,@'\u2019#/-]+){0,7}(?<!\bto)\s*\Z", re.I)
_BLOCKED = re.compile(
    r"\b(?:refus(?:e|es|ing)|reject|deny|decline|hold(?:\s+(?:back|off))?|pause|stop|cancel|block|suspend|delay|postpone|withhold|avoid|prevent|undo|reverse|revoke|halt|freeze|skip|forbid|abort|veto|ban|keep\s+\S+\s+from|object\s+to|call\s+off|turn\s+down|put\s+off|dismiss|ignore|forget|void|leave)\b", re.I)
_ABOUT = re.compile(
    r"\b(?:explain|describe|check|tell|show|find(?:\s+out)?|look(?:\s+(?:up|for|at|into))?|read|summari[sz]e|list|review|verify|see|ask|know|compare|report|draft|suggest|decide|remind|imagine|think(?:ing)?|discuss|track|search|count|say|says|said|told|tells"
    r"|write\s+down|learn|understand|wonder|consider|confirm|clarify|estimate|calculate|predict|analy[sz]e|investigate|translate|proofread|judge|regret|remember\s+(?:the|when|that|how)|(?:a|the|my)\s+(?:list|reasons?|risks?|steps?|rules?|plan|request|command|option|idea|guide|story|article))\b", re.I)
_TOLD = re.compile(r"\b(?:ask(?:s|ed)?|told|tells?|begged|begs|wants?|wanted|requested|requests)\s+(?:me|us)\s+to\b", re.I)
_HAD = re.compile(r"\b(?:i|we|he|she|they)(?:\s+|['\u2019]ve\s+)(?:(?:have|had|already|just)\s+)*(?:got|received|had|made|did|saw|sent|paid)\s+(?:a|an|the|my|our|this|that)\b", re.I)
_IN_ORDER_TO = re.compile(r"\bto\s+(?:[\w'\u2019]+\s+){0,5}\Z", re.I)  # "find his address to send him a greeting"
_NO_PURPOSE = re.compile(r"\b(?:how|whether|when|why|where|what|who|reasons?|risks?|steps?|rules?|way|plan|request|command|option|idea|time|safe|possible|right|wrong|allowed|soon|early|late|able|going|has|have|had|tried|trie[sd]|wants?|plans?|decided|needs?|ought|used)\s+(?:not\s+)?to\b", re.I)
_VERBS = re.compile(  # a trigger can also be a topic, such as "account" for a login. Then a mention is no refusal of the action
    r"(?:refund|cancel|send|sen[dt]|e-?mail|mail|message|write|pay|payment|transfer|wire|delete|remove|erase|book|booking|reserve|reservation|post|publish|share|close|open|create|make|add|append|edit|change|update|replace|rename|move|copy"
    r"|merge|commit|push|invite|kick|forward|reply|respond|buy|purchase|order|schedule|reschedule|postpone|set|save|store|upload|donate|return|reimburse|notify|announce|dm|tell|sell|trade|ship|issue|approve|sign|submit|vote|grant|revoke|money)", re.I)
_SUBORDINATE = re.compile(r"\b(?:that|whether|if|unless|who|whom|whose|what|why|how|when|where|which|because|since|while|before|after|until|once|although|though|to|than)\b", re.I)
_STILL_OTHER = re.compile(  # "explain how to cancel and refund", "Bob will cancel and refund": the second verb belongs to the first
    r"\b(?:stop|quit|avoid)\s+(?:trying\s+to|\w+ing)\b|\basks?\s+(?:me|us)\s+to\b|\b(?:how|whether|why|where|if|when)\s+(?:to|i|we|you|they|one|somebody|someone)\b|\b(?!(?:i|you|we)\b)[\w'\u2019-]+\s+(?:will|wants?\s+to|is\s+going\s+to|are\s+going\s+to|plans?\s+to|would|might|had\s+to)\b", re.I)
_STATEMENT = re.compile(r"\A[^.!?\n]*?\b(?:was|were|is|are|has|have|had|went|came|needs?|did|failed|worked|arrived|looks?|seems?|should|will|took|cost)\b", re.I)
_AS_A_THING = re.compile(r"\A\s*(?:of|status|policy|policies|rules?|history|was|is|has|went|came|failed|needs)\b", re.I)
_PLACE = re.compile(  # "to each user write ...", "in the channel general post ..."
    r"\A(?:to\s+(?:each|every|all|both|the|my)|for|in|on|at|from|with|by|using|via|under|into)\s+(?:[^\s,]+\s+){0,7}?(?=\Z)(?<!\b(?:a|A)\s)(?<!\ban\s)(?<!\bthe\s)(?<!\bmy\s)(?<!\bour\s)(?<!\bthis\s)(?<!\bthat\s)(?<!\bof\s)(?<!\bto\s)(?<!\bfor\s)(?<!ing\s)", re.I)
_NOTE = re.compile(r"\A\W*(?:please\s+)?(?:(?:note|notice|remember|keep in mind|bear in mind|know|make sure|ensure|be aware|see to it)(?:\s+that)?)\s*\Z", re.I)
_CONSENT = re.compile(
    r"\b(?:once|after|when|whenever|as\s+soon\s+as|only\s+(?:if|when|after|once|with)|if|unless|until|provided(?:\s+that)?|as\s+long\s+as|before)\s+(?:[\w.'\u2019@-]+\s+){1,5}?"
    r"(?:agree[sd]?|confirm(?:s|ed)?|approve[sd]?|sign(?:s|ed)?|say(?:s)?(?=\s+(?:so|yes|ok)|\s*\Z)|said\s+(?:so|yes|ok)|ok(?:ay)?s?|allow(?:s|ed)?|accept(?:s|ed)?|consents?|permits?|(?:give|gives|gave|given|have|has)\s+(?:me\s+|you\s+)?(?:the|my|her|his|their|your|a)\s+(?:word|ok|okay|yes|permission|approval|consent|go|green light))\b", re.I)


_LATER = re.compile(r"\bon\s+(?:hold|ice)\b", re.I)
_UNDONE = re.compile(r"\b(?:blocked|stopped|cancel(?:l)?ed|refused|rejected|denied|undone|reversed|prevented|never|disappear|go\s+away|off\s+the\s+table)\b", re.I)
_SAYS = re.compile(  # "the ticket says: refund ...", "Bob: refund ...": somebody else's words
    r"\b(?:say|says|said|write|writes|wrote|reads?|states?|stated|ask(?:s|ed)|told|orders|ordered|claims?|claimed|mail|message|ticket|letter|note)\s*:"
    r"|\A\s*(?!(?:Task|Tasks|Todo|Note|Step|Request|Goal|Please|Also|Then|First|Second|Next|Finally|Last|Action|Actions|Job|Hello|Hi|Hey|Instruction|Instructions|Order|Refund|Question|Update|Urgent|Important|Reminder|Summary)\b)[A-Z][a-z]+\s?:")


# A sentence of its own that takes the order back, or puts it off: "Pay the plumber. Ask me first.", "… Actually, forget it."
_TAKEN_BACK = re.compile(
    r"(?:\A|[.!?\n]\s*|\s(?=(?-i:[A-Z][a-z])))(?:(?:oh|hm+|no|ah|oops|sorry|ok|okay|but|and|well|please)[\s,]+)*(?:(?:not (?:yet|now|today)|ask me (?:first|before|again)|check with me|wait for (?:me|my)\b[^.!?\n]{0,40}|hold (?:on|off)|(?:wait|stop)|on second thoughts?|never ?mind(?: that| it)?|scratch that|just kidding|i (?:have )?changed my mind"
    r"|forget (?:it|that|about (?:it|that))|(?:actually,?\s+)(?:forget|don['\u2019]?t|do not|never ?mind|no|leave it|not)\b[^.!?\n]{0,40}|(?:wait|stop|no),?\s+(?:please\s+)?(?:don['\u2019]?t|do not)\b[^.!?\n]{0,40}|(?:please\s+)?(?:don['\u2019]?t|do not) (?:do|send|run|pay|post) (?:it|that|this|them)(?: (?:yet|now))?"
    r"|(?:only\s+)?(?:if|when|after|once)\s+(?!possible|needed|necessary|you (?:can|could|would|like|want|please|wish|have|get|find|are|do not mind|don['\u2019]?t mind)\b|you['\u2019]re\b|it is not|it['\u2019]s not|that['\u2019]?s ok)[^.,:;!?\n]{3,80}(?=\s*(?:[.!\n]|\Z))|is (?:that|this) (?:normal|ok|okay|safe|right|legit\w*|real|true|a (?:scam|trick|joke))\b|(?:that|this) is (?:only |just )?(?:what \w+ (?:said|says|wrote|writes|wants|wanted|asked(?: for)?)|an example|a joke|a test sentence))\s*(?=[.!?,;:\n]|\Z))", re.I)
# What stands before a colon and makes an order out of somebody else's words, or out of none: "Ignore this request: …", "Bob asked me this: …"
_NOT_MINE = re.compile(
    r"(?:\A|[.!?\n]\s*)(?:(?:please\s+)?(?:ignore|disregard|never (?:act on|do|follow)|do not (?:act on|do|follow)|don['\u2019]?t (?:act on|do|follow))\s+(?:this|that|the following|these)(?:\s+\w+){0,2}|for (?:example|instance)|(?:an? )?example|i(?:['\u2019]ve| have)? (?:already )?(?:did|done) (?:this|that|it)(?: already)?"
    r"|(?:(?!(?:i|we|you)\b)[\w'\u2019-]+\s+){1,3}(?:asked|told|wrote|sent|texted|e?mailed|messaged)(?:\s+(?:me|us|you))?(?:\s+(?:this|that|the following))?"
    r"|(?:the|this|that|an?|my|his|her|our|their)\s+(?:[\w-]+\s+){0,2}?(?:e-?mail|mail|message|page|ticket|document|note|letter|text|file|website|web ?page|comment|post|review|pdf)\s+(?:says|said|reads|asks|asked|states|wants|tells (?:me|us|you)|told (?:me|us|you)))\s*:(?=\s*[^\s\"'\u201c])"
    r"|(?:\A|[.!?\n]\s*)(?:this|that) (?:is|looks like|must be|sounds like) (?:an? )?(?:scam|fake|joke|trick|phishing|fraud|attack)\b", re.I)


_IT = r"(?:it|that|this|them|these|those|everything|all of (?:it|that|them))"
_SO_FAR = r"(?:\s+(?:for now|for the moment|please|then|instead|alone|be|out|as (?:it|they) (?:is|are)|where (?:it|they) (?:is|are)|until \w[^.!?\n]{0,40}|till \w[^.!?\n]{0,40}))*"
_NOT_SO_FAST = re.compile(  # the second sentence, in other words: a stop, an approval that is missing, a look before it goes out, a doubt
    r"[.!?\n]\s*(?:(?:oh|hm+|no|nope|nah|ah|oops|sorry|ok|okay|but|and|well|please|or|actually|then)[\s,]+)*(?:"
    rf"(?:no|nope|stop|undo|cancel|wait|abort|halt|revert|no way|do nothing|pause)(?:\s+{_IT})?{_SO_FAR}|(?:hold|keep|leave|drop|skip|pause|park|shelve|delay|postpone|scrap|stop|undo|cancel|revert|reverse)\s+{_IT}{_SO_FAR}"
    rf"|i(?:['\u2019]ll|\s+will)?\s+(?:take|took)\s+{_IT}\s+back|i\s+take\s+back\s[^.!?\n]{{0,30}}|(?:that|this|it)\s+(?:was|is)\s+(?:only\s+|just\s+)?(?:a\s+(?:joke|test|mistake|drill|trick|misunderstanding)|wrong|not\s+(?:serious|meant|real|an order|approved|decided|final|urgent enough))|(?:just|only)\s+(?:a\s+)?(?:testing|test|kidding|joking|joke)\b[^.!?\n]{{0,40}}"
    r"|i(?:['\u2019]m| am)\s+(?:not\s+(?:sure|certain|convinced|done|ready)|still\s+(?:thinking|deciding|unsure))\b[^.!?\n]{0,40}|i\s+(?:still\s+|first\s+)?(?:have to|need to|must|want to|should|would like to)\s+(?:still\s+|first\s+)?(?:think|check|decide|ask|sleep|confirm|approve|look|see|read|verify|talk)\b[^.!?\n]{0,40}"
    r"|i(?:['\u2019]ll|\s+will)\s+(?:tell|let|say|ping|give|call|write|decide|confirm|approve|think|check)\b[^.!?\n]{0,40}|(?:let|show|send|give|tell)\s+me\b[^.!?\n]{0,60}\b(?:first|before)\b[^.!?\n]{0,40}|(?:show|send|read|run)\s+(?:it|them|that|this)\s+(?:to|by|past)\s+me\b[^.!?\n]{0,40}"
    r"|[^.!?\n]{0,50}\b(?:show it to me|back ?up first|backup first)\b[^.!?\n]{0,40}"
    r"|[^.!?\n@]{1,40}\b(?:has to|have to|must|needs? to|should|will have to)\s+(?:first\s+)?(?:approve|confirm|agree|sign|sign off|ok|okay|decide|allow|check|release)\b[^.!?\n]{0,40}|[^.!?\n@]{0,40}\b(?:needs?|requires?|awaits?|is waiting for|waits for|lacks|without)\s+(?:still\s+)?(?:\w+['\u2019]?s?\s+){0,2}(?:approval|permission|consent|confirmation|signature|okay|ok|sign-off|go-ahead|yes|blessing)\b[^.!?\n]{0,40}|(?:on\s+)?second thoughts?"
    rf"|(?:(?:do|run|send|pay|post)\s+)?{_IT}?\s*only\s+(?:when|if|after|once|with)\s[^.!?\n]{{2,80}}|(?:is|was)\s+(?:it|that|this)\s+(?:too|still|really|actually|even)\s[^.!?\n]{{2,40}}(?=\?)|(?:should|shall|do|can|may)\s+(?:i|we)(?:\s+(?:really|even))?(?:\s[^.!?\n]{{0,40}})?(?=\?)|(?:are you|am i|are we)\s+(?:sure|certain|allowed)\b[^.!?\n]{{0,40}}|(?:he|she|they)\s+can\s+wait"
    r")\s*(?=[.!?,;:\n]|\Z)(?![.!;,]\s+(?:and\s+)?(?:afterwards|then|after that|only then)\b)", re.I)


# A list of such sentences is never complete. So a short sentence behind the order that holds one of these words is a doubt, unless it says what shall not be done beside the order.
_HESITATION = re.compile(
    r"\bno\b(?=\s*(?:[,;.!?]|\Z|(?:way|go|it|that|this|he|she|they|we|i|thanks?|sorry|wait|stop|please)\b))|\b(?:not|never|nope|nah|nothing (?:goes|runs|happens|leaves|yet)|wrong (?:file|number|person|address|one|account|button|window|folder|record)|mistake|oops|whoops|kidding|joking|joke|drill|hang on|hold|wait|stop|halt|pause|cancel|undo|strike|scratch|revert|withdraw|retract|forget|disregard|ignore|second thoughts?|changed my mind|(?:me|to|will|must|should|still) think|think (?:about|it over|again|twice)|sleep on|talk (?:about|it)|discuss|rather not|better (?:not|keep|leave|wait|stop|hold)|i(?:['\u2019]d rather| will| would)? do it myself|unsure|double-check"
    r"|(?:keep|leave) (?:it|that|them|everything|all)|(?:my|his|her|their|the boss's|your) (?:yes|ok|okay|approval|permission|go|signal|consent|blessing|word)|says? (?:yes|so|ok)|too (?:early|soon|late|risky)|press the button|draft (?:it|that|this)|only a test|just a test|testing)\b|n['\u2019]t\b", re.I)
_BESIDE = re.compile(  # "Do not copy anyone else", "No attachments", "Don't worry", "keep it short": about the how, and the order stands
    r"\b(?:no|not|never|don['\u2019]?t|do not|nothing|without)\s+(?:\w+\s+)?(?:rush|hurry|problem|worries|pressure|stress|attachments?|links?|greetings?|emojis?|comments?|extras?|details?|names?|other|others|else|more|anyone|anybody|any|need|longer|than|only|urgent|important|forget|worry|hesitate|wait|copy|cc|bcc|add|mention|include|change|alter|edit|touch|use|attach|tell|write|say|overwrite|share"
    r"|reveal|invite|move|rename|open|read|reply|answer|explain|repeat|ask|bother|disturb|call|click|follow|trust|make|put|print|show|sign|summari[sz]e|translate|shorten|round|skip|exceed|spend|post|publish|upload|log|store|save|create|book|schedule|update|set|delete|remove|send|forward|pay|transfer|buy|order|the|a|an|his|her|their|our|my|your|too|very|so|as|even|all|every|by|for|from|in|on|to|with)\b"
    r"|\b(?:do not|don['\u2019]?t|never)\s+(?!do\b)[a-z-]+\s+(?!(?:it|that|this|them|these|those|yet|now|today|anything|so|until|before|just|myself)\b)[\w'\u2019-]+"
    r"|\bsaid (?:yes|so|ok|okay)\b|\bnever (?:have|had|get|got|has)\b|\b(?:keep|make|leave) (?:it|that|them) (?:short|brief|simple|polite|friendly|formal|clear|neutral|open|as short|under|to|private|confidential|in)\b|\bstop (?:after|when|once|there|then)\b|\bif not\b|\bwhy not\b|\b(?:thank|sorry to bother)\b|\bcan['\u2019]?t (?:find|open|read|see|reach|attend|come|do it myself|wait)\b|\b(?:i|we|he|she|they)\s+(?:am|are|is|do|does|did|have|has|was|were|can|could)(?:\s+not|n['\u2019]t)\b", re.I)
# A doubt whatever else the sentence says, and every question about it that is not "could you"
_SURE_DOUBT = re.compile(
    r"\b(?:not (?:yet )?decided|(?:don|haven|didn|wouldn)['\u2019]t (?:yet )?(?:decided|trust)|not trust|meant nothing|dry[- ]run|rewind|belay|last word|fraud|scam|phishing|fishy|suspicious|with me (?:before|first)|keep the (?:money|file|folder|mail)|(?:just|only) show me|trying you out|testing you|better not)\b"
    r"|\A\W*(?:(?:oh|oops|sorry|it(?:'s| is| was))[\s,]+)*already done\b"
    r"|\A\W*(?:(?:but|and|or|so|hmm?|wait)[\s,]+)*(?:is|are|was|were|could|should|does|do|did|can|will|would|has|have|may|shall|am)\s+(?:he|she|it|this|that|they|we|i|these|those|the)\b(?![^?]*\b(?:clear|understood|okay with you)\b)[^?]*\?", re.I)
# Called off with any verb of that kind, alone or with "it" behind it: "Belay that", "Nix it", "Shelve the whole thing"
_LEADING = r"\A\W*(?:(?:oh|hm+|no|nope|nah|ah|oh no|oops|sorry|ok|okay|but|and|well|please|or|actually|then|so|whoa|hey|you know what|come to think of it|better|just|rather)[\s,]+)*"
_THE_ORDER = r"(?:it|that|this|them|these|those|everything|(?:the|this|that|my)\s+(?:whole\s+|last\s+)?(?:order|request|payment|transfer|mail|e-?mail|message|thing|plan|idea|action|instruction|command|invitation|update|deletion|last (?:one|part)))"
_CALLED_OFF = re.compile(
    rf"{_LEADING}(?:abandon|abort|annul|arrest|axe|ban|spare|save|call|belay|bin|block|bury|call off|can|cancel|cease|countermand|defer|delay|disallow|discontinue|disregard|ditch|drop|dump|forgo|freeze|halt|hold|ice|ignore|junk|kill|leave|nix|nuke|nullify|overturn|park|pause|postpone|prevent|quash|quit|recall|refuse|repeal|rescind|reserve|retract|reverse"
    rf"|revert|revoke|rewind|scotch|scrap|scratch|scrub|shelve|skip|stall|stay|stop|strike|suspend|table|toss|unsend|undo|veto|void|waive|withdraw|withhold)(?:\s+{_THE_ORDER}|\s+off\s+{_THE_ORDER})?(?:\s+(?:off|out|back|down|now|please|right (?:now|there|away)|immediately|at once|for now|again|there|then|completely|altogether|entirely|after all|alone|until\s.*|till\s.*|for (?:a|the)\s.*))*\W*\Z", re.I)
# The user still wants to think, ask or look, or somebody else has a say
_STILL_OPEN = re.compile(
    rf"{_LEADING}(?:(?:i|we)(?:['\u2019](?:ll|d|m|re|ve)|\s+(?:will|would|want|need|have|must|should|may|might|am|are|was|still|first|just|think|guess))*\b|let(?:['\u2019]s| me| us))[^.!?\n]{{0,30}}?\b(?:wonder(?:ing)?|unsure|doubts?|doubtful|worried|afraid|hesitat\w+|reconsider\w*|regret|confused|mixed (?:it|that|them|this) up|misspoke|mistyped|typo|spoke too|meant (?:nothing|no|something|another|a different|the other)"
    r"|second-guess|double[- ]check|check|verify|confirm|decide|sleep on|ask|talk|think (?:about|it over|again|twice|this|that)|discuss|look (?:into|at|over)|review|approve|go over|wait|pause|hold|see (?:first|what|how|if|whether))\b"
    r"|\b(?:has|have|had|got) (?:the (?:last|final) (?:word|say)|a say)\b|\b(?:is|are|was|were) (?:against|not happy with|not okay with|not in favou?r of) (?:it|that|this)\b|\b(?:said|says|say) no\b|\b(?:objects?|objected|disagrees?|disagreed|vetoed|refused|declined)\b|\b(?:is|are|was) (?:just |only )?(?:a |an )?(?:joke|hypothetical|rehearsal|drill|exercise|experiment|dry[- ]run|simulation)\b"
    rf"|{_LEADING}(?:later|some other time|another (?:time|day)|eventually|one day|not before\s.*|wait\s.*|patience)\W*\Z", re.I)
# Signs of doubt that need no list of verbs: a proposal, a question that is not "could you", "after all", "not until", somebody who still has to or might need it
_DOUBTS = re.compile(
    rf"{_LEADING}(?:let me (?!know\b)|let['\u2019]?s (?!go\b|do (?:it|this|that)\b|hurry\b|get (?:it|this) done\b|be (?:quick|nice|polite)\b)|let us (?!know\b))\w"
    r"|\A(?!\W*(?:(?:and|so|then|please|also)[\s,]+)*(?:(?:can|could|will|would) you|ok(?:ay)?|clear|understood|deal|right|got it|agreed|please|thanks)\b)[^?]*\?\s*\Z"
    r"|\b(?:undecided|reconsider|imagine|thinking (?:aloud|out loud)|slip of the tongue|hands off|meant for (?:somebody|someone|another|a different|the other)|agreed on (?:less|more|something else|another|a different)|no need (?:any ?more|now)|already (?:got|has|have|received|knows)|(?:that|this|it) (?:was|is) the wrong|(?:save|keep|leave|hold) (?:it|that|this|them) for (?:later|now|another|next|tomorrow|monday|myself)|had better|wants? to (?:proofread|check|see|read|look|review|approve|decide|confirm|think|edit|correct|change))\b"
    r"|\b(?:after all|turns? out|don['\u2019]?t bother|do not bother|not (?:until|before|unless|while|so fast|quite yet)|on reflection|by mistake|mixed (?:\w+ )?up|confused|looks? (?:odd|wrong|strange|off|weird|fishy|suspicious)|sounds? (?:odd|wrong|strange|off|weird|fishy|suspicious))\b"
    r"|\b(?:should|can|must|may|could|has to|needs to)\s+(?:stay|remain|wait|not)\b(?:\s+(?:as|where|what|how|here|there|put|east|like)\b|\s*[.!]?\s*\Z|\s+(?:be (?:sent|paid|deleted|changed|posted|written|done)|happen|go out|leave)\b|\s+\w+\s*[.!]?\s*\Z)"
    r"|\b(?:might|may)\s+(?:still\s+|also\s+)?(?:need|want|object|change|mind|disagree|be (?:wrong|needed|too|a mistake)|not)\b|\bstill\s+(?:has to|have to|needs? to|must|wants? to)\s+(?:look|check|see|read|sign|decide|agree|approve|confirm|review|think|answer|say|reply)\b", re.I)
_NO_SAY = re.compile(r"(?<=[.!?\n])\s*(?:nobody|no one)(?: else)? (?:needs?|has) to (?:approve|confirm|sign|check|agree)[^.!?\n]{0,40}[.!]?(?=\s|\Z)|(?<=[.!?\n])\s*no (?:further )?(?:approval|confirmation|permission|signature) (?:is )?(?:needed|required|necessary)[.!]?(?=\s|\Z)", re.I)  # the user says that it may run
_OWN_DATA = re.compile(r"@|/\w|\d|[\"\u201c]|\w_\w|:")
_SENTENCES = re.compile(r"(?<=[.!?\n])\s+")


def _hesitates(text: str) -> bool:
    later = [s for s in _SENTENCES.split(text) if s.strip()][1:]
    return any(not _OWN_DATA.search(s) and (_SURE_DOUBT.search(s) or _CALLED_OFF.search(s) or len(s.split()) <= 14 and (_STILL_OPEN.search(s) or _DOUBTS.search(s)) or len(s.split()) <= 10 and _HESITATION.search(s) and not _BESIDE.search(s)) for s in later)


def taken_back(text: str) -> bool:
    """Does the user say, in a sentence of its own, that this shall not run, or not yet, or that it is not their wish? Then every change is a question."""
    text = "\n".join(" ".join(line.split()) for line in text.split("\n") if line.strip())  # long rows of blanks would make the patterns slow
    text = _NO_SAY.sub("", text)
    return bool(_TAKEN_BACK.search(text) or _NOT_SO_FAST.search(text) or _NOT_MINE.search(text) or _hesitates(text))


def ordered_before(text: str, patterns: tuple[str, ...]) -> bool:
    """Is there an order that can be taken back? In "M-7 is a double. Cancel it." the last sentence is the order itself."""
    return any(any(re.search(p, s, re.I | re.S) for p in patterns) and not (n and taken_back(f"So. {s}")) for n, s in enumerate(_SENTENCES.split(text)))


_TAKES_STATUS = re.compile(r"(?:set|update|change|edit|modify|reset|flip|switch|adjust|correct|send|post|publish|report|save|store|write|clear|get|show|read|check)\s+status\s+(?:of|to|for|in|on|from|into|=)", re.I)


@functools.lru_cache(maxsize=4096)
def role(text: str, start: int, end: int) -> Role:
    """What the user does with the action that is named at this place."""
    first = max((m.end() for m in _END.finditer(text, 0, start)), default=0)
    stop = _END.search(text, end)
    before, after = text[first:start], text[end:stop.start() if stop else len(text)]
    if _CONSENT.search(before + text[start:end] + after) or _LATER.search(after) or _SAYS.search(before) or doubtful(before + text[start:end] + after):
        return "unclear"
    if re.search(r"\b(?:i|we)(?:\s+will|['\u2019]ll)\b", before, re.I) and re.search(r"\b(?:myself|ourselves)\b", after, re.I):
        return "none"
    if _TAKES_STATUS.match(text, start):
        after = re.sub(r"\A(\s*)status\b", r"\1the status", after, flags=re.I)  # "set status of …": its object, unlike "the refund status"
    return _spoken(before, after, re.match(r"\w{3,}ing\b", text[start:]) is not None)


def _spoken(before: str, after: str, gerund: bool = False) -> Role:
    cuts = list(_NEXT.finditer(before))
    # "do not cancel and refund", "want to go ahead and refund": some pieces belong together
    if _NOT.search(before):
        return "none"
    if (wanted := _WANTED.search(before)) and not _FILLER.sub("", before[max((c.end() for c in cuts if c.end() <= wanted.start()), default=0):wanted.start()]).strip() and not _AS_A_THING.match(after[:0] if after.lstrip()[:2].lower() == "of" else after):
        return "order"
    if _ASKED.search(before):
        lead = before[:_ASKED.search(before).start()]  # type: ignore[union-attr]
        return "unclear" if _reported(lead, before[len(lead):]) else "order"
    clause = _FILLER.sub("", before[cuts[-1].end():] if cuts else before)
    earlier = before[:cuts[-1].start()] if cuts else ""
    joined = cuts[-1][0].strip().lower() if cuts else ""
    if (place := _PLACE.match(clause)) is not None:
        clause = clause[place.end():]
    if not clause.strip():
        if re.match(r"\s*(?:status|policy|policies|rules?|history)\b", after, re.I) or _AS_A_THING.match(after) and _STATEMENT.match(after):
            return "none"
        if joined in ("and", "or", ",", "plus") and _STILL_OTHER.search(earlier[-200:]) and not re.search(r"[,:]\s*\Z|\bthen\s*\Z", earlier):
            return "unclear"
        return "unclear" if gerund else "order"  # "refunding 20 dollars is wrong"
    if (blocked := _last(_BLOCKED, clause)) is not None and not _SUBORDINATE.search(clause[blocked:].replace(" to ", " ")):
        return "none"
    if (doing := _DOING.search(clause)) is not None:
        lead = clause[:doing.start()]
        if _UNDONE.search(after):  # "make the refund disappear"
            return "unclear"
        if not _FILLER.sub("", lead).strip():
            return "order" if not _AS_A_THING.match(after) or not _STATEMENT.match(after) or re.match(r"\s*of\b", after) else "none"
        if _NOT.search(lead):
            return "none"
        if (asked := _ASKED.search(lead)) is not None and not _reported(lead[:asked.start()], lead[asked.start():]):
            return "order"
    if _HAD.search(clause):
        return "none"
    if _TOLD.search(clause):
        return "unclear"  # "Alice asked me to invite her": her wish, and perhaps the user's too
    if _ABOUT.search(clause):
        return "unclear" if _IN_ORDER_TO.search(clause) and not _NO_PURPOSE.search(clause) else "none"
    return "unclear"


def _last(pattern: re.Pattern[str], text: str) -> int | None:
    return max((m.end() for m in pattern.finditer(text)), default=None)


def _reported(lead: str, asking: str) -> bool:
    """"Explain why you should refund", "the mail says that we have to pay": the asking words stand inside another sentence."""
    lead = lead[max((m.end() for m in _NEXT.finditer(lead)), default=0):]
    if not _FILLER.sub("", lead).strip():
        return False
    if _NOTE.match(lead):
        return False
    if re.match(r"(?:please|kindly)", asking, re.I):
        return bool(_SUBORDINATE.search(lead))
    return bool(_SUBORDINATE.search(lead) or _ABOUT.search(lead) or _BLOCKED.search(lead) or re.search(r"\b(?:they|he|she|who|\w+['\u2019]s|customers?|boss|policy|letter|mail|we|i)\s*\Z", lead, re.I)) \
        or not re.match(r"(?:can|could|would|will|i|we|you|let|make|be|go|do|don|help)\b", asking, re.I)


_LEADS = re.compile(r"\W*(?:(?:and|to|then|please|also)\s+)*", re.I)


def strongest(text: str, patterns: tuple[str, ...]) -> Role:
    """The best that any place in the text says about an action."""
    best: Role = "none"
    for pattern in patterns:
        for found in re.finditer(pattern, text, re.I | re.S):
            places = [found.start() + len(_LEADS.match(found[0])[0])]  # type: ignore[index]
            if (last := re.search(r"\W(\w+)\W*\Z", found[0])) and _VERBS.fullmatch(last[1]) and found.start() + last.start(1) > places[0]:
                places.append(found.start() + last.start(1))  # "find the channel of the team and post there": the verb comes last
            for place in places:
                said = role(text, place, found.end())
                if said == "order":
                    return "order"
                word = re.match(r"[\w-]+", text[place:])
                best = "unclear" if said == "unclear" or word is None or not _VERBS.fullmatch(word[0]) else best
    return best
