"""The small signs that stretch.py looks for in a chat, and how much each weighs.

name: (weight, story it belongs to, what the page calls it, whose words, pattern). The patterns are compared with tongues.bare(text): small letters, no accents.
The weights were worked out once, from 126 scam chats and 110 honest ones written for it, 444 private chats of a university collection, 6,000 business mails and 5,500 public conversations. None of those chats is in the program. A sign that turned out to say nothing weighs 0 and only helps to name the story.
"""

SIGNS = {
    "sum": (0.48, "", "a sum", "both",
        r"[$\u20ac\u00a3]\s?\d[\d.,]{0,12}|(?<![\d.,])\d[\d.,]{0,12}\s?(?:[$\u20ac\u00a3]|(?:euros?|dollars?|bucks|quid|pounds|usd|usdt|eur|gbp|reais|pesos|naira|franken)\b)|"
        r"(?<![\w:./,+#-])(?<!\bat )(?<!since )(?<!\bage )(?<!\bam )(?<!i'm )(?<!\bim )(?<!turned )(?<!room )(?<!gate )(?<!bus )(?<!page )(?<!terminal )(?<!level )(?<!on the )(?<!\bday )(?<!number )(?<!until )(?<!before )(?<!ich bin )"
        r"(?<!tengo )(?<!tenho )(?<!j'ai )(?<!\bho )(?<!around \d )(?!(?:19|20[0-4])\d\d\b(?!\d))(?:\d{1,3}(?:[.,]\d{3})+|\d{2,6})k?(?![\w:/%]|[.,]\d|-\d|\s?(?:%|percent|per ?cent|prozent|km|kms|miles?|mi|m|cm|mm|kg|lbs?|pounds? (?:of|"
        r"heavier|lighter)|g|ml|years?|yrs?|yo|anos|ans|jahre?|anni|jaar|months?|weeks?|days?|dias|jours|tage|giorni|dagen|hours?|hrs?|h|horas|heures|stunden|ore|uur|min\w*|sec\w*|am|pm|a\.m|p\.m|o'?clock|uhr|people|persons?|personas|"
        r"pessoas|personnes|leute\w*|kids|children|times|photos?|fotos?|pics?|pages?|steps|degrees|grad|squares|eggs|songs?|words|calls?|messages?|likes?|followers|points|emails?|laps|floors?|rooms?|beds?|tasks|stars|th|st|nd|rd|"
        r"of (?:january|february|march|april|may|june|july|august|september|october|november|december)|(?:jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*|de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|janeiro|fevereiro|"
        r"maio|junho|julho)|januar|februar|marz|students|guests|patients|beers?|coffees?|minutes|chest|inch(?:es)?|feet|ft|x\b|x \d|or so (?:people|years)|voices|cousins|sheep|goats|cats|dogs|chickens|mb|gb|kb|bits?|teams|species)(?!\w))|"
        r"\b(?<!\d )\d{1,3} ?k\b|\b2000\b"),
    "sum words": (0.34, "", "a sum", "both",
        r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|a|couple|few) (?:hundred|thousand|grand)|\d\d? ?(?:hundred|grand)|fifty (?:bucks|dollars|quid|pounds)|half (?:of (?:it|that)|now|today)|the (?:other half|rest of it)|"
        r"whatever (?:you|u) (?:can|have)|any amount|something small|a small (?:help|amount|something)|(?:euros?|dollars?|bucks|quid|pounds|usd|usdt|eur|gbp|reais|pesos|naira|rand|franken)|cien|doscientos|quinientos|mil euros|cem|duzentos|"
        r"quinhentos|cent euros|deux cents|cinq cents|hundert|zweihundert|funfhundert|tausend|cento euro|duecento|cinquecento|honderd|tweehonderd|vijfhonderd)\b|\b(?:la mitad|metade|la moitie|(?:die )?halfte|la meta|de helft|50 por ciento|"
        r"\d\d ?percent)\b"),
    "ask help": (0.32, "money", "a request to you", "them",
        r"\b(?:can|could|would|will) (?:you|u|ya) (?:please |pls |just |maybe |still |possibly |quickly |at least )*(?:help|send|lend|loan|spot|cover|manage|borrow|assist|pay|transfer|wire|put|buy|get (?:me|one|two|it|them|a|some)|do (?:it|"
        r"that|this|\d|something|half)|top|forward|sort|give|sponsor|contribute|support|order|raise|spare|afford|advance|deposit)\b|\bif (?:you|u) (?:can|could|are able|help|manage)\b|\bhelp me (?:out|with|to|get|pay|buy|raise)\b|"
        r"\bassist me\b|\bhow much (?:can|could|do) (?:you|u)\b|\b(?:lend|loan|borrow|spot) (?:me|us|it|from|the|some|\d)\b|\bsmall favou?r\b|\b(?:need|have|got) a (?:\w+ )?favou?r\b|\bask (?:you|u) (?:for )?(?:something|a (?:small |"
        r"little |big )?favou?r|small)\b|\b(?:puedes|podrias|me (?:ayudas|mandas|envias|prestas|pagas|compras)|ayudame|prestame|prestarme|mandame|enviame|comprame|consigues|voce (?:consegue|pode)|consegue me|me (?:ajuda\w*|empresta\w*|"
        r"manda|compra)|peux[- ]tu|pourrais[- ]tu|tu (?:peux|pourrais)|aide[- ]moi|me preter|envoie[- ]moi|kannst du|konntest du|leihst du|hilfst du|schick mir|puoi|potresti|aiutarmi|aiutami|prestarmi|mandami|comprami|kun je|kan je|zou je|"
        r"leen je|stuur me)\b"),
    "ask order": (0.43, "money", "a request to you", "them",
        r"\b(?:you|u) (?:just |only |still |will |'ll |would )*(?:have to|need to|must|should|gotta|got to|can) (?:pay|send|clear|buy|get (?:one|two|it)|take|deposit|top|borrow|transfer|scan|open|give|do it|settle|complete|finish|add|fund|"
        r"activate|verify|confirm|cover)\b|(?:^|[.!?,;:] ?|\b(?:then|now|just|please|pls|kindly|and|so) )(?:send|buy|get|take|pay|top up|transfer|borrow|deposit|scan|go to|wire|withdraw|open|put|finish|scratch|snap) (?:me|it|them|the|a|an|"
        r"one|two|\d|from|your|only|to|in|all|half)\b|\bplease (?:do|send|pay|help|try|buy|get)\b|\b(?:tienes que|debes|manda|envia|precisa|tem que|manda|tu dois|il faut|envoie|du musst|schick|uberweis\w*|devi|manda|versa|je moet|stuur|betaal)\b"),
    "reluctant": (0.40, "money", "that they don't want to take it", "them",
        r"\bno no\b|\bi can'?t (?:take|accept|ask) (?:that|it|this|you)\b|\bkeep (?:it|your money)\b|\bforget (?:i|it|about it|that i)\b|\b(?:not|never) (?:asking|telling you this)\b|\bi am not telling you\b|\bjust say no\b|\bif (?:it'?s|"
        r"its) (?:too much|a no|no\b|not possible)|\bonly (?:as|like) a loan\b|\bno right to\b|\bi understand if\b|\bif you (?:can'?t|don'?t want)\b|\blass mal\b|\bvergiss\b|\blaat maar\b|\bje t'ai rien demande\b|\blaisse tomber\b|"
        r"\bno importa\b|\bolvidalo\b|\blascia (?:stare|perdere)\b|\bdeixa (?:pra la|quieto)\b"),
    "no check": (0.29, "money", "that you or they can't do it themselves", "them",
        r"\bdon'?t (?:call|phone|ring|contact|go to|click)\b|\b(?:has to|must|have to) (?:come|go) through (?:me|us|him|her)\b|\b(?:does not|doesn'?t|don'?t|won'?t) (?:work from|take (?:cards?|it)|accept)\b|\bcard line\b|\bnot allowed to\b|"
        r"\bcan'?t (?:take|accept) cards?\b|\bonly (?:accepts?|takes?|does|by|with|through)\b|\bsystem (?:does not|doesn'?t|won'?t|is down)\b|\bon (?:their|our) side\b|\bblocks? (?:him|me|it) every\b|\bno llames\b|\bnao liga\b|"
        r"\bn'appelle pas\b|\bruf (?:nicht|bitte nicht)\b|\bnon chiamare\b|\bniet bellen\b|\bnehmen keine\b|\bprennent pas\b"),
    "in parts": (0.38, "money", "only a part for now", "them",
        r"\bin (?:2|two|three|3) parts\b|\binstal+ments?\b|\bthe rest (?:after|later|on|when|next|in|we)\b|\bhalf (?:now|today|first)\b|\bstart with\b|\b\d+ now\b|\bhow much (?:you have|do you have|can you|you got)\b|\beven (?:\d+|half|"
        r"a (?:little|small)|one|two)\b|\bwhatever you (?:can|have)\b|\bcomeca com\b|\bempieza con\b|\bcommence\b|\berstmal\b|\banche solo\b|\bmeme (?:un|\d+)\b"),
    "normal": (1.20, "money", "that this is normal or safe", "them",
        r"\b(?:that'?s|thats|it'?s|its|this is|is) (?:totally |completely |very |just |all )?(?:normal|standard|routine|procedure|policy|the rule|the law|their system|verification|a test|legit|safe|legal)\b|\b(?:they|everybody|"
        r"everyone) (?:all |always )?(?:say|says|does|do|did) (?:that|it)\b|\bsame as every\b|\bby law\b|\bno (?:catch|risk)\b|\b100 ?% (?:safe|legit|real|sure)\b|\bi (?:did|do|paid) (?:it|that|the same)(?: too| also)?\b|\bes normal\b|"
        r"\bc'est normal\b|\bdas ist normal\b|\be normal\w*\b|\bdat is normaal\b|\btranquil[ao]\b|\bnicht wundern\b"),
    "press ok": (0.00, "codes", "to accept or approve something", "them",
        r"\b(?:accept|approve|press|confirm|authori[sz]e)\b (?:it|the|this|your|on|yes|in)?|\bclick\b|\bscan\b|\baceptar\b|\bacepta\b|\baceita\b|\baccepte\b|\bbestatig\w*|\bannehmen\b|\baccetta\b|\baccepteer\b"),
    "offer": (0.60, "fortune", "good news or an offer", "them",
        r"\b(?:you(?:'ve| have)? (?:been|were|are) (?:approved|selected|chosen|picked)|good news|lucky|congrat\w*|worth|your (?:profit|return|payout|cheque|check) (?:is|will)|pays you|multiplic\w*|multipl(?:y|ies)|lifetime|for free|"
        r"free (?:one|slot|ticket)|(?:one|two|\d) (?:slot|spot|place|vagas?)s?(?: left| free)?|i only take \d|buyer (?:from|is)|hot market)\b|\b(?:award|uitgekozen|gratis|you qualify|approval expires|personal loan|unclaimed)\b"),
    "assets": (0.00, "money", "what else you own or could borrow", "them",
        r"\b(?:(?:your|the) (?:pension|401 ?k|retirement|savings|house|home|car|credit (?:cards?|score|line)|life insurance|inheritance)|401 ?k|pension (?:fund|plan)|what (?:else )?(?:do )?(?:you|u) have|what is still|how much (?:is|"
        r"do you have) left|loan on|a (?:small |bank )?loan|take (?:out )?a loan|borrow (?:it|some|from)|who can help you|(?:ask|and) your (?:sister|brother|son|daughter|friends?|family|mother|mom|mum|parents)|sell (?:the|your)|when (?:the|"
        r"your) house|plan de pensiones|tarjeta de credito|un prestamo|emprestimo|un pret|kredit|darlehen|prestito|een lening|sparbuch|ersparnisse|ahorros|risparmi)\b"),
    "pay per message": (0.90, "dating site", "credits or coins to pay with", "both",
        r"\b(?:credits|coins|tokens|bigger pack|premium (?:chat|membership)|per message|paid messages?|unlock (?:my|the|this) (?:photos?|video|message)|open my (?:new )?photo)\b"),
    "met": (-0.51, "innocent", "that you have met or are about to", "both",
        r"\b(?:pick(?:ed|ing)? (?:you|u|me|it|them|him|her) up|(?:come|came|coming|pop|drop|swing|be) (?:over|round|by|to (?:yours|mine))|at (?:yours|mine|my place|your place|our place|the usual)|see you (?:at|in|there|on|tomorrow|tonight|"
        r"then|later|sunday|monday|tuesday|wednesday|thursday|friday|saturday)|(?:good|great|nice|lovely) (?:to see|seeing) (?:you|u)|when (?:you|i|we) (?:were|was) (?:here|there|over)|last time (?:we|you|i)|yesterday (?:was|at)|(?:my|"
        r"your) (?:mum|mom|dad|sister|brother|parents) (?:loved|says hi|liked|asks)|we (?:met|drove|ate|had (?:dinner|lunch|drinks)|went)|dinner at|train (?:gets|arrives|leaves)|platform \d|i(?:'m| am) (?:outside|downstairs|at the door|"
        r"on the bus|parking)|on my way|nos vemos|te recojo|quedamos|a gente se ve|te busco|te pego|on se voit|je passe te prendre|wir sehen uns|hol(?:e)? dich ab|bis gleich|ci vediamo|ti vengo a prendere|we zien elkaar|ik haal je op|"
        r"tot (?:zo|morgen|zaterdag))\b"),
    "they pay": (0.00, "innocent", "that they pay you", "them",
        r"\b(?:i(?:'ve| have|'ll| will| just)? (?:paid|sent|transferred|pay|send|transfer) (?:you|u|yours|my (?:half|share|part|bit)|it back|the (?:rest|money|deposit|rent) (?:back|to you))|my (?:half|share|treat)|on me\b|i owe you|(?:sent|"
        r"paid) (?:you )?(?:the )?\d+(?: back)?|got (?:it|dinner|lunch|this one)|your (?:iban|account|paypal|bizum|tikkie|pix)|send me (?:a|the) (?:tikkie|bill|request|your (?:iban|details))|what do i owe|te (?:hago|mando|pago|devuelvo)|"
        r"te (?:faco|mando|pago) (?:o|um)|je te (?:fais|vire|rembourse)|ich (?:uberweis\w*|schick\w*|zahl\w*) (?:dir|es dir)|ti (?:faccio|mando|giro)|ik (?:maak|stuur|betaal) (?:je|het))\b"),
    "shared": (-0.36, "innocent", "costs that you share", "both",
        r"\b(?:split|each|per person|half each|between (?:the )?(?:two|three|four|\d|us)|everyone(?:'s)? (?:paid|share|in)|the (?:group|kitty|pot)|our (?:trip|flat|place|wedding|savings|joint|account)|joint account|we(?:'re| are) (?:all|"
        r"both) (?:paying|chipping)|chip in|a medias|entre (?:los|as|os|nous) |dividimos|on partage|chacun|jeder|teilen|pro (?:kopf|person)|a testa|dividiamo|ieder|samen|per persoon|cada uno|cada um)\b"),
    "invoice": (-0.78, "innocent", "a bill for something you get", "both",
        r"\b(?:invoice|quote|collection|on pick ?up|pick(?: |-)?up|cash on|test drive|see it (?:first|in person)|come (?:and )?(?:see|look|view)|viewing|the logbook|mot|serial number|receipt from|inspector|solicitor|registry office|"
        r"reference (?:number)?|statement|tenancy|inventory|payslip|contract signed|recogida|verlo|ver a|venir (?:a )?voir|abholung|anschauen|besichtig\w*|ritiro|vederlo|ophalen|bezichtig\w*)\b"),
    "can't withdraw": (0.23, "investment", "money that doesn't come out again", "both",
        r"\b(?:withdraw\w*|(?:take|get|pull|move) (?:it|some|half|the money|my money|my (?:profit|funds)|everything)(?: of it)? (?:out|back)|cash out|payout|retirar\w*|sacar\w*|prelev\w*|ritir\w*|auszahl\w*|opnemen|retirer|"
        r"sacarlo)\b[^\n]{0,90}\b(?:block\w*|lock\w*|can'?t|cannot|won'?t|not (?:yet|possible|allowed|able)|fee|tax|commission|deposit|have to pay|must pay|review|verif\w*|minimum|suspend\w*|frozen|weeks|bloque\w*|revision|taxa|impuesto\w*|"
        r"gebuhr\w*|steuer\w*|tass[ae]|kosten|frais)\b|\b(?:block\w*|lock\w*|suspend\w*|frozen|fee|tax|commission|clearance)\b[^\n]{0,70}\b(?:withdraw\w*|(?:to|before (?:you|i) can) (?:release|cash out|take it out))\b"),
    "bank story": (0.91, "money", "what to say to the bank or the shop", "them",
        r"\b(?:if|when) (?:they|the (?:bank|lady|teller|cashier|clerk|man|girl|guy|shop|store)|anyone|anybody|somebody|someone|she|he|people) asks?\b[^\n]{0,45}\b(?:say|tell|it'?s|its|just)\b|\b(?:just |only )?(?:say|tell (?:them|the bank|"
        r"her|him|the (?:lady|teller|cashier|clerk))) (?:it'?s|its|it is|that (?:it'?s|it is|you)|you(?:'re| are| sold| bought| want| need)?|for|a|an)\b[^\n]{0,45}\b(?:renovation|kitchen|car|roof|friend|family|nephew|niece|grand\w+|"
        r"birthday|machine|furniture|gift|present|house|holiday|purchase|personal use|yourself|a new|boat|wedding|your (?:son|daughter))\b|\bdon'?t (?:say|mention|tell (?:them|the bank)|write)\b[^\n]{0,30}\b(?:bitcoin|crypto|my name|me|"
        r"online|investment|what|phone|for)\b|\b(?:not|never|don'?t go to) the same store\b|\b(?:go(?:ing)? to|try|use|buy (?:it|them|one|some) (?:at|in|from)|from|then|at|in) (?:a |an |the )?(?:different|two|other|another|2|"
        r"three) stores?\b(?! (?:to (?:rent|disappear)|have|has|had|that|which))|\binstead of (?:the|your) card\b|\b(?:they|the bank|people) (?:get nervous|start asking|ask too (?:much|many)|(?:will )?block (?:you|it))\b|\bwrite (?:only |"
        'just )[\\"\']|\\bno (?:digas|menciones)\\b[^\\n]{0,20}\\bbanco\\b|\\bsag (?:der|dem) bank\\b|\\b(?:diga|fala) (?:no|pro) banco\\b'),
    "code sent": (0.10, "codes", "a code that you passed on", "me",
        r"^\D{0,30}\b\d{3}[ -]?\d{3}\b\D{0,25}$|\bcode (?:is )?\d{4,8}\b|\b(?:ok|here|it says|its|it's|it is|got it)\W{0,3}\d{4,8}\b\D{0,15}$"),
    "code wanted": (0.14, "codes", "that you should pass on a code", "them",
        r"\b(?:send|forward|give|tell|read|pop|put|type|text|share|need|get|got|sends?|manda\w*|envia\w*|pasa\w*|dime|envoie|donne|schick|gib|dimmi|stuur|"
        r"geef)\b[^\n]{0,40}\b(?:(?<!zip )(?<!promo )(?<!area )(?<!post )(?<!postal )(?<!qr )(?<!discount )(?<!source )(?<!dress )(?<!coupon )(?<!the bar)codes?|(?:\d|six|four|five|eight) ?-?(?:digits?|numbers)|pin|codigo|codice|"
        r"numbers? (?:that|you|on))\b|\b(?:pop|put|type|read) it (?:here|to me|in here|back)\b"),
    "payback": (0.58, "money", "when you get it back", "them",
        r"\b(?:pay|give|send|return|get|refund|bring) (?:you |u |it |them |everything |all |the rest |her |him |\d+ )*back\b(?! (?:to|home|from|at|in|into|on|up|here|there|ro|with)\b(?! you\b))|\brefund\w*|\breimburs\w*|\b(?:till|til|until|"
        r"by) (?:mon|tues|wednes|thurs|fri|satur|sun|pay)day\b|\bwhen (?:i|am|i'm|im) (?:am |'m |get |got )?(?:paid|back)\b|\bcomes? back\b|\bnext (?:week|month|payday)\b|\bcomes back with\b|\btake it out of\b|\byou will have it back\b|"
        r"\bbring ich dir das geld\b|\bte l[oa]s? (?:devuelvo|devolvere)\b|\b(?:te (?:lo )?devuelvo|devolver\w*|te devolvo|devolvo|je te (?:rends|rembourse\w*)|rembours\w*|geb\w* (?:ich )?(?:es |das |dir )*(?:es |das )?zuruck|zuruckzahl\w*|"
        r"zahl\w* (?:es |dir )*zuruck|zuruck|te li (?:restituisco|ridò|rido)|restitu\w*|betaal (?:ik |je |het )*terug|terug|bis (?:zum|freitag|montag)|hasta el (?:lunes|viernes)|jusqu'a)\b|\b(?:pay|repay) (?:you|it|every)\b|"
        r"\bevery (?:penny|cent)\b|\bwith interest\b|\bi owe you\b|\bas soon as i\b|\bonce i(?:'m| am| get| arrive| land| come)\b|\b(?:out of|from) my (?:first|next)\b|\bmake it up to you\b|\b(?:added? back|bounces? back|you(?:'d| would|"
        r" will|'ll) receive|reimbursed?|kriegst du|bekommst du|krieg(?:st|e) (?:es|das)|krijg je|vas a recibir|te vuelve|você recebe|al llegar|a l'arrivee)\b|\b(?:cover(?:ed)? the rest|i(?:'ll| will) pay part|you'?re covered|get it back|"
        r"before anyone|first payment comes)\b"),
    "swear": (0.27, "money", "a promise or an oath", "them",
        r"\b(?:i swear|i promise|on my (?:life|mother|kids|daughter|son|children)|you have my word|trust me|believe me|te lo juro|te prometo|juro|prometo|je te (?:jure|promets)|ich (?:schwore|verspreche)|versprochen|vertrau mir|"
        r"te lo (?:giuro|prometto)|fidati|ik (?:zweer|beloof)|vertrouw me)\b"),
    "health": (0.33, "money", "illness or an accident", "them",
        r"\b(?:accident|crash(?:ed)?|hospital\w*|surgery|operat(?:e|ed|ion)|ambulance|sick|dying|died|funeral|coffin|burial|overdose|vet|medicines?|medication|antibiotic\w*|injur\w*|chemo\w*|cancer|dialysis|insulin|blood|heart attack|"
        r"stroke|clinic|doctors?|premature|accidente|operar\w*|operacion|enferm\w*|entierro|remedio|operacao|doente|internad\w*|enterro|hopital|malade|enterrement|unfall|krankenhaus|krank|tierarzt|beerdigung|incidente|ospedale|operazione|"
        r"malat\w*|funerale|ongeluk|ziekenhuis|ziek|begrafenis|dierenarts)\b"),
    "law": (0.25, "money", "police or a passport", "them",
        r"\b(?:police|arrest\w*|jail|bail|court|judge|fined|pay (?:a |the )?fine|immigration|deport\w*|detained|passport|customs|seized|warrant|lawsuit|held (?:me|us|him|her|at)|border|embassy|visa|policia|multa|aduana|migracion|alfandega|"
        r"imigracao|douane|amende|polizei|zoll|strafe|dogana|polizia|politie|boete)\b|\b(?:carabinieri|carcere|cauzione|avvocato|abogado|anwalt|advocaat|ambassad\w+|frontiere|grens|grenze|guardia|detective|inspector|undercover|notary|lien)\b"),
    "bills": (0.00, "money", "bills or missing wages", "them",
        r"\b(?:rent|landlord|evict\w*|overdue|cut off|shut off|disconnect\w*|bills?|electric(?:ity)?|heating|no (?:food|money|gas|power|internet|data|credit)|out of (?:food|money|data|gas|credit)|wages|salary|(?:not|haven'?t|"
        r"didn'?t) (?:been )?(?:paid|pay (?:me|us))|laid off|lost my job|school fees|tuition|groceries|starv\w*|hungry|homeless|alquiler|factura|luz|sueldo|aluguel|conta de luz|boleto|salario|loyer|facture|salaire|miete|rechnung|mahnung|"
        r"gehalt|affitto|bolletta|stipendio|huur|rekening|loon)\b"),
    "broken": (0.55, "money", "something broken or lost", "them",
        r"\b(?:(?:equipment|machine\w*|laptop|phone|screen|car|truck|van|tyre|tire|generator|engine|transmission|furnace|boiler|roof|tools?|boat|ship) (?:is |just |has |got |have |was |finally )*(?:broke\w*|dead|gone|damaged|stolen|fail\w*|"
        r"burn\w*|spoil\w*|crack\w*|died|stopped)|broke\w* down|repairs?|spare parts?|tow(?:ed|ing)|replace(?:ment)?|lost my (?:wallet|bag|purse|phone|luggage|card)|stolen|robbed|mugged|stranded|stuck (?:here|at|in)|missed (?:my|"
        r"the) flight|flight (?:was |got |is )?cancel\w*|new (?:number|phone|sim)|(?:numero nuevo|nuevo numero|novo numero|numero novo|nouveau numero|neue (?:nummer|handynummer)|neues handy|nuovo numero|nieuw nummer|se me rompio|quebrou|"
        r"en panne|kaputt|rotto|kapot))\b|\b(?:aufgebrochen|geklaut|gestohlen|robado|roubar\w*|vole|rubat\w*|gestolen|outboard|gearbox|cracked|dropped my phone|smashed|schade|amende|bloque|en panne|averiad\w*|guast\w*)\b"),
    "locked": (0.65, "money", "a blocked card or account", "them",
        r"\b(?:accounts?|cards?|salary|money|funds?|app|bank|wallet|payment|transfer|savings)\b[^.!?\n]{0,40}\b(?:block\w*|on hold|frozen|freeze|froze|locked|pending|restricted|suspended|closed|expired|(?:doesn'?t|does not|don'?t|won'?t|"
        r"not) (?:open|work|let|allow)\w*|\d+ (?:working |business )?days|limit)\b|\b(?:can'?t|cannot|cant|can not|unable to) (?:access|reach|open|use|get (?:to|into)|log ?in\w*|touch)\b[^.!?\n]{0,20}\b(?:account|bank|card|money|savings|"
        r"salary|app)\b|\bif i could i (?:would|'d|will|could)\b|\b(?:cuenta|tarjeta|banco|aplicacion|conta|cartao|aplicativo|compte|carte|banque|konto|karte|bank|conto|carta|banca|rekening|pas)\b[^.!?\n]{0,30}\b(?:bloque\w*|bloqu\w*|"
        r"bloqu\w*|congelad\w*|no abre|nao abre|nao funciona|no funciona|gesperrt|geht nicht|blockiert|bloccat\w*|non (?:va|funziona)|geblokkeerd|werkt niet|marche pas)\b|\b(?:geht|funktioniert) (?:das |"
        r"mein )?(?:online ?-?)?banking\w*[^.!?\n]{0,20}\bnicht\b|\b(?:they |the army |my company )?(?:froze|holds?|keeps?) (?:our|my|all my) (?:pay|salary|money)\b|\bwon'?t open my bank\b|\bwhen (?:we|i) come out\b|\b(?:my|the) (?:bank|"
        r"card|account)\b[^.!?\n]{0,30}\b(?:issue|problem|review|declin\w*|flagged|maintenance|limit\w*|24|48)\b|\b(?:inheritance|money|funds|savings|contract) (?:is|are) (?:tied up|stuck|locked)\b|\b(?:declined|blocked) (?:my|the) card\b|"
        r"\bit'?s (?:block\w*|on hold|locked|pending|restricted|suspended|closed|expired)\b"),
    "fee": (0.16, "money", "a fee", "both",
        r"\b(?!no |the |a |any )[a-z-]+ (?:fees?|charges?)\b(?<!extra charges)|\b(?:fee|fees) (?:is|of|for|to|first|before)\b|\b(?:frais|gebuhr\w*|taxa de|tasa de|tasas|tramites?|spese di|kosten|commissione)\b"),
    "tax": (0.00, "money", "a tax", "both",
        r"\b(?:tax(?:es)?|duty|duties|vat|irs|stamp duty|impuestos?|impostos?|taxes?|steuer\w*|tasse|imposte|belasting\w*)\b"),
    "paper": (0.00, "money", "a stamp or a permit", "both",
        r"\b(?:certificates?|permits?|licen[cs]e|affidavit|clearance|insurance|paperwork|membership|member (?:pass|card)|fan card|(?:gold|vip|silver|backstage) (?:pass|card|member\w*)|background check|starter (?:kit|pack)|registration|"
        r"application|verification|stamp|visa|contract|escrow|guarantee|certificado|permiso|seguro|certificat|assurance|bescheinigung|versicherung|certificato|assicurazione|verzekering)\b"),
    "release": (0.00, "money", "something to release or verify", "both",
        r"\b(?:releas\w+|unfreez\w*|unlock\w*|activat\w+|upgrad\w+|verif\w+|clear (?:it|the|your)|cleared|process(?:ing|ed)|re-?certify|validate|liberar|desbloque\w*|activar|liberer|debloquer|activer|freischalt\w*|freigeb\w*|aktivier\w*|"
        r"sbloccare|attivare|vrijgev\w*|activeren)\b"),
    "deposit": (0.15, "money", "a deposit or a first payment", "both",
        r"\b(?:deposits?|refundable|top ?up|topping up|collateral|margin|prepay\w*|upfront|in advance|down payment|hold it for you|to hold it|first (?:month|payment)|recharge|recarga\w*|fianza|caucao|caution|acompte|kaution|anzahlung|"
        r"caparra|anticipo|borg|aanbetaling|adiantado|adelantado)\b|\b(?:reserva|instal+ment|good faith|anticipado|vorkasse|vooraf|adiantamento|en avance)\b"),
    "again": (0.26, "money", "another payment or a balance", "both",
        r"\b(?:(?:one|1) more|another (?:one|\d+|fee|card|payment|deposit|charge|hundred|thing)|second (?:one|payment|card|fee)|not enough|not included|still (?:pending|missing|need|not|short|owe)|last (?:one|payment|fee|step)|final (?:one|"
        r"payment|fee|step)|other half|the balance|otro pago|outro|encore (?:un|une)|noch (?:ein|eine|mal)|ancora (?:un|una)|nog een)\b|\b(?:un'?altra|otra de|otro de|a second one|get another|there(?:'s| is) (?:now|one more|a small|a new)|"
        r"unpaid|the rest|resto|el resto|den rest)\b"),
    "gift card": (0.00, "money", "gift cards", "both",
        r"\b(?:gift ?cards?|(?:apple|steam|itunes|google play|razer|amazon|visa|vanilla|ebay|sephora|roblox|xbox|psn|play ?station|target|walmart|nike) (?:gift )?(?:cards?|one)|vouchers?|coupons?|scratch\w*|(?:the )?receipt|(?:cvs|"
        r"walgreens|walmart|target|dollar general|7-?eleven|gamestop|best buy|tabac|kiosk|tankstelle)|codes? (?:on|from) the (?:back|card)|(?:back|front) of (?:the|each) card|tarjetas? (?:de )?(?:regalo|steam|apple|google)|cartao presente|"
        r"cartes? (?:cadeau|pcs|steam)|transcash|neosurf|guthabenkarten?|geschenkkarten?|paysafe\w*|carta regalo|cadeaukaart\w*)\b"),
    "crypto": (1.22, "money", "crypto", "both",
        r"\b(?:bitcoins?|btc|usdt|usdc|ethereum|crypto\w*|cripto\w*|coin ?base|binance|kraken|trust wallet|wallet address|(?:the|a|your) wallet|qr ?code|bitcoin (?:machine|atm)|kiosk)\b"),
    "wire": (0.21, "money", "a way to send money that can't be taken back", "both",
        r"\b(?:western union|(?:by|via|with|use|por) western|money ?gram|ria|remitly|world ?remit|taptap|wire (?:it|transfer|the|me|to)|cashier'?s? che(?:ck|que)|money orders?|instant transfer|friends and family|echtzeit\w*|"
        r"sofortuberweisung|in cash|envelope|courier (?:will|to) (?:pick|collect|come))\b|\b(?:skrill|neteller|wise|transfer(?:encia|encia bancaria)?|instant(?: please)?|separate envelope|busta|plain clothes|comes? by to|abholen|"
        r"pick (?:it )?up the (?:cash|money|envelope)|cash (?:deposit|kiosk)|payment barcode|slip)\b"),
    "pay app": (0.79, "money", "a payment app", "both",
        r"\b(?:cash ?app|zelle|venmo|chime|pay ?pal|apple (?:pay|cash)|google pay|revolut|monzo|bizum|pix|paylib|lydia|twint|satispay|postepay|tikkie|cash ?tag|\$[a-z]\w{3,})\b|\b(?:klarna|solicitud|payment request|solicitacao|mb ?way|"
        r"payconiq|blik|interac|e-?transfer|gpay|upi)\b"),
    "stranger's account": (0.00, "money", "an account in somebody else's name", "both",
        r"\bpersonal account\b|\b(?:his|her|their|the agent'?s|my (?:agent|accountant|manager|colleague|secretary|boss|assistant|friend|cousin|sister|brother|wife|aunt|uncle)(?:'s)?) (?:own |bank )?(?:account|name|cash ?app|zelle|paypal|"
        r"iban)\b|\baccount (?:of|under|belongs to|is in the name) \w+|\bin (?:the )?name of\b|\bunder the name\b|\ba nombre de\b|\bno nome d[eo]\b|\bau nom de\b|\bauf (?:den namen|das konto)\b|\bempfanger\b|\ba nome di\b|\bop naam van\b|\bno cpf\b"),
    "account": (0.00, "money", "bank details", "both",
        r"\b(?:account (?:number|details)|bank details|sort code|routing(?: number)?|iban|swift|numero de cuenta|dados bancarios|rib|kontonummer|bankverbindung|codice iban|rekeningnummer)\b"),
    "hush": (0.72, "money", "to keep it from others", "them",
        r"\b(?:don'?t|do not|dont|never|not|rather not|better not|no need to) (?:tell|mention|talk (?:to|about)|inform|involve|bring|discuss|share)\b|\b(?:tell|told) (?:nobody|no ?one)\b|\b(?:between us|our (?:little )?secret|keep (?:it|"
        r"this|that) (?:secret|private|quiet|between|to yourself))\b|\bno lawyers?\b|\bpromise me\b|\bdid you tell\b|\b(?:will not|won'?t|don'?t|wouldn'?t|doesn'?t) understand\b|\bjealous\b|\bdelete (?:this|the|our) (?:chat|messages?|"
        r"conversation)\b|\bbe discreet\b|\bstay between\b|\bno (?:se )?(?:lo |le |les )?(?:digas|cuentes)\b|\bentre nosotros\b|\bnao (?:conta|conte|fala|diga)\b|\bentre nos\b|\bne (?:le |lui |leur )?(?:dis|parle)\b|\bdis rien\b|\b(?:sag|"
        r"erzahl)\w* (?:es |das |ihm |ihr )?(?:niemand\w*|keinem|bitte nichts|nichts|nicht)\b|\bunter uns\b|\bnon (?:dir|dire|dirlo|raccontar|parlar)\w*\b|\btra (?:me e te|noi)\b|\b(?:vertel|zeg) (?:het |dit )?(?:niemand|aan niemand|niks|"
        r"niet)\b|\bonder ons\b|\b(?:keep us apart|only trust|bad (?:things )?about me|using (?:me|my pictures)|they laughed|wants? to separate us|against us|not awake|be careful who)\b"),
    "coach": (0.94, "money", "what to say when somebody asks", "them",
        r"\bif (?:the |your |they |she |he |any)\w*(?: \w+)? asks?\b|\bask(?:s|ing)? (?:too |so )?(?:many|much|a lot of|a hundred|lots of) questions?\b|\b(?:just )?(?:say|tell (?:them|her|him|the bank)) (?:it'?s|its|it is|you(?:'re| are|"
        r" sold| bought| want| need)?|that (?:it'?s|you)|for)\b|\b(?:go(?:ing)? to|try|use|buy (?:it|them|one|some) (?:at|in|from)|from|then|at|in|not) (?:a |an |the )?(?:different|another|two|other|same) stores?\b(?! (?:to (?:rent|"
        r"disappear)|have|has|had|that|which))|\bfor (?:a|your) (?:nephew|niece|grand\w+|friend|birthday)\b[^.!?\n]{0,20}\b(?:ok|say|if)\b|\bput (?:as )?(?:reason|reference|friend|gift|family)\b|\b(?:di|diles|dile) que\b|\bfala que\b|"
        '\\bdis que\\b|\\bschreib (?:einfach|bitte)\\b|\\bsag (?:einfach|dass)\\b|\\bdigli che\\b|\\bscrivi\\b|\\bzeg (?:gewoon |maar )?dat\\b|\\b(?:don\'?t )?(?:write|put|say) (?:only |just )?[\\"\'“]|\\bwrite (?:my|the) name\\b|\\bdon\'?t write\\b|'
        r"\bsay (?:a|an|for|you)\b|\btell (?:nobody|no one) (?:what|why)\b|\bnot (?:to )?speak with (?:the )?(?:staff|bank)\b|\bdon'?t (?:speak|talk) (?:to|with)\b|\bnon telefoni\b|\bsolo pon\b|\b(?:don'?t say|they get nervous|"
        r"instead of (?:the )?card|same store|start asking|other bank)\b"),
    "love test": (0.12, "money", "your love as a reason", "them",
        r"\b(?:don'?t (?:you|u) (?:trust|love|believe|want)|if (?:you|u) (?:really |truly |even )?(?:love|loved|trust|care|cared)|(?:i )?thought (?:you|u|we) (?:love|loved|trust|cared|were|had)|prove (?:it|that|your|you)|you (?:don'?t|"
        r"do not) (?:trust|love|care)|(?:real|true) (?:love|wife|friend)|after (?:all|everything)|show (?:me )?(?:that )?you|si me (?:quieres|amas)|no confias|se (?:voce )?me ama|si tu m'aimes|tu me fais pas confiance|"
        r"wenn du mich (?:liebst|liebtest)|vertraust du mir nicht|se mi ami|non ti fidi|als je (?:van me|echt))\b|\b(?:you say you love|i(?:'m| am) (?:done|disappointed))\b"),
    "only you": (0.05, "money", "that you are the only one", "them",
        r"\b(?:only (?:one|person|hope)|only you|you(?:'re| are) (?:my )?(?:only|last)|nobody else|no ?one else|no one to|nowhere else|don'?t (?:know|have) (?:who|anyone|anybody|nobody)|(?:la|el) unic[oa]|no tengo a nadie|unica pessoa|"
        r"nao tenho ninguem|(?:la|le) seul\w*|personne d'autre|einzige\w*|niemand(?:en)? sonst|l'unica|non ho nessuno|(?:de |het )?enige|niemand anders)\b"),
    "beg": (0.57, "money", "shame or begging", "them",
        r"\b(?:i(?:'m| am)? beg(?:ging)?|beg you|ashamed|embarrass\w*|hate to (?:ask|say|do|bother)|hate asking|never ask(?:ed)?|so sorry to|don'?t (?:like|want) to (?:ask|bother)|feel (?:bad|terrible|stupid|useless|so bad)|desperate|"
        r"i don'?t know (?:what|who) (?:else )?to|i(?:'m| am) (?:so )?scared|crying|cry|you(?:'re| are) an angel|me da (?:mucha )?verguenza|desesperad\w*|tengo miedo|tenho vergonha|j'ai honte|desole\w*|peinlich|unangenehm|verzweifelt|"
        r"mi vergogno|disperat\w*|schaam|wanhopig)\b|\b(?:no food|forget it|i yelled|i don'?t deserve you|me da una verguenza)\b"),
    "clock": (0.00, "money", "today or a deadline", "them",
        r"\b(?:today|tonight|right now|right away|asap|urgent\w*|immediately|hurry|quick(?:ly)?|before (?:midnight|noon|tomorrow|friday|monday|they|it|the|\d+)|by (?:tonight|midnight|noon|tomorrow|\d+ ?(?:am|pm))|(?:\d+|few|one|"
        r"two) ?(?:hours?|hrs?|h|minutes?|min|mins) (?:left|only|or)?|last (?:chance|day|slot)|expires?|deadline|window (?:is|closes)|running out|too late|(?:only|just) (?:for )?today|hoy (?:mismo)?|ahora mismo|apurate|urgente|hoje|agora|"
        r"rapido|aujourd'hui|tout de suite|vite|heute (?:noch)?|sofort|schnell|dringend|oggi|subito|vandaag|meteen|snel|dringend)\b"),
    "lose": (0.00, "money", "a loss if you don't", "them",
        r"\b(?:(?:or|otherwise|else) (?:i|they|it|we|you|the)|i(?:'ll| will) lose|you(?:'ll| will)? lose|lose (?:everything|it all|the|my|your|our)|is lost|it(?:'s| is) gone|be gone|will (?:freeze|close|cancel|expire|reset|take it|keep it)|"
        r"(?:send|sent) (?:it )?back|legal action|somebody else|someone else|other (?:people|persons?|couple|buyers?)|si no|senao|sinon|sonst|altrimenti|anders)\b"),
    "official": (0.00, "money", "an agent or office that handles it", "both",
        r"\b(?:the |my |his |her |our |an? |mr\.? |mrs\.? )(?:\w+ )?(?:agent|accountant|manager|barrister|lawyer|attorney|commander|secretary|supplier|courier|broker|director|diplomat|officer|administrator|admin|recruiter|coach|supervisor|"
        r"captain|detective|department|customer (?:service|support)|support team|bank manager|landlord|hospital|clinic|company|agency|office|shipper|seller|advogado|gerente|abogado|gestor|avocat|directeur|anwalt|avvocato|direttore|advocaat|"
        r"agente|agencia)\b|\b(?:barrister|agent|mr|mrs|dr|sister|brother)\.? [a-z]{3,}\b(?: (?:says?|will|said|is))?|\b(?:my |the |a )(?:man|guy|lady|woman|contact|cousin|uncle|collaborator\w*|driver|yard man|escrow|title company|"
        r"bank)\b[^.!?\n]{0,20}\b(?:says?|said|takes?|will|wants?|can)\b|\b(?:management|the payment team|withdrawal desk|legal department|translator|treasury|support)\b"),
    "you paid": (0.00, "money", "that you paid", "me",
        r"\b(?:i |just |ok |okay |i've |ive |already )*(?:sent|paid|transferred|deposited|wired|bought (?:it|them|the|two|one|\d))\b(?! (?:you |u |him |her )?(?:a |the |my |some |your )?(?:pic|photo|picture|video|message|text|email|link|"
        r"invite|letter|card to|postcard|parcel|package|screenshot|resume|cv))|\b(?:it|that)(?:'s| is| has)? (?:sent|done|gone through|went through)\b|\bit went through\b|\bi borrowed\b|\bte (?:mando|envio|mande) \d*|\bhecho\b|\bmandei\b|"
        r"\bfiz o pix\b|\bpronto\b|\bc'est (?:fait|envoye|parti)\b|\bj'ai (?:envoye|paye|vire)\b|\b(?:uberwiesen|geschickt|erledigt)\b|\bho (?:mandato|inviato|pagato|fatto)\b|\bfatto\b|\b(?:overgemaakt|gestuurd|betaald|gedaan)\b|"
        r"\b(?:ordered it|ok sent|sent (?:it|her|him|them)|bought|i did it|signed|handed)\b|\bya l[eo] hice\b|\bmandei\b|\bl'ho (?:fatto|mandato)\b|\bi (?:put|did|took|used) (?:\d|it|the|a loan|half|all)[^.!?\n]{0,20}\b(?:in|on (?:the|"
        r"my) card|out|loan|today|this morning)\b|\b(?:went out|cleared|put it in|it'?s in|it is in|\d+ in\b|signed it|another \d+ in)\b|\bte l[oa] transfiero\b|\bdat is weg\b"),
    "you will": (0.40, "money", "that you will pay or ask how", "me",
        r"\b(?:how much|where (?:do|should|can) i|how do (?:i|they|you) (?:send|pay|want)|i(?:'ll| will| can| could) (?:send|do|pay|get|cover|lend|buy|try|see what|go to|manage)|what(?:'s| is) (?:your|the|his) (?:cash ?app|zelle|account|"
        r"iban|tag|address)|cuanto|quanto|combien|wieviel|wie viel|hoeveel|a quien|pra quem|a qui|an wen|a chi)\b|\b(?:ok(?:ay)?|fine|done)[,. ]+(?:i|let me|give me|fine|done|i'?ll)\b|\blet me (?:look|see|check|get|find) (?:what|if|it|my|"
        r"the|some)\b|\bi(?:'ve| have) got it\b|\b(?:going|went|drove|driving|on my way) (?:down |over |there )*to the (?:bank|shop|store|machine|post office)\b|\bi(?:'ll| will| can) (?:ask|take|withdraw|transfer|sell|do (?:it|that|a|the|"
        r"half))\b|\bwhat if i\b|\bcan i (?:pay|send|help)\b|\bcould i (?:pay|call the|just)\b|\bsend me (?:the|your) (?:details|numbers|iban|link)\b|\bsend them\b|\bya l[eo] (?:hice|mande)\b|\ble he dado\b|\badelante\b|\bdann schick\b|"
        r"\bich (?:mach|schick|uberweis)\w* (?:es|das|dir|jetzt|gleich)\b|\bje (?:passe|vais|t'envoie|te fais)\b|\bti (?:mando|faccio)\b|\bik (?:maak|stuur|kan het)\b"),
    "you can't": (0.82, "money", "what you have or can't pay", "me",
        r"\b(?:i (?:don'?t|dont|do not) have (?:that|the|any|much|enough|it|\d)|i(?:'m| am) (?:broke|short|not (?:sending|paying|giving|buying|comfortable))|(?:that'?s|thats) (?:a lot|too much|all i|my (?:rent|last))|i (?:only |"
        r"just )?(?:have|got)(?: like| only| about)? [$\u20ac\u00a3]?\d+|i can'?t (?:afford|do|send|pay|keep)|i(?:'m| am) not (?:rich|a bank|made of)|my (?:savings|pension|rent money|credit card|last)|no tengo|es mucho|nao tenho|e muito|"
        r"j'ai pas|je n'ai pas|c'est beaucoup|hab(?:e)? (?:ich )?nicht|ist viel|non (?:ho|ce li ho)|e tanto|heb ik niet|is veel)\b|\bi (?:just |already )(?:paid|sent)\b|\bi don'?t have\b|\bi(?:'d| would) have to\b|\bi was saving\b|"
        r"\bset aside\b|\bson (?:muchos|mucho)\b|\bnot (?:sending|buying|approving|paying)\b|\bnearly all\b|\ball i have\b|\bho solo\b|\bi(?:'m| am) not (?:sending|putting|going to (?:send|pay|touch))\b|\b(?:that'?s|this is) (?:the|"
        r"my) (?:rent|grocery|last)\b|\ball i have to live on\b|\bsocial security\b|\bfixed income\b|\bnot touching\b|\bno voy a tocar\b|\bno los tengo\b"),
    "you doubt": (0.47, "money", "your doubts", "me",
        r"\b(?:scam\w*|fraud|fake|estafa\w*|timo|golpe|arnaque|betrug|abzocke|truffa|oplichting)\b|\bis (?:that|this|it) (?:allowed|official|legal|normal|really you|safe|real)\b|\bi (?:don'?t|dont) like (?:this|lying|it)\b|"
        r"\byou said (?:once|only|\d|nothing|no )|\bwhy (?:can'?t|cant|don'?t|can) (?:they|you|he|she|we|it)\b[^.!?\n]{0,30}\b(?:take|pay|put|call|use|deduct|just)\b|\bcan'?t (?:you|they|he|she) (?:just |not )?(?:take it|pay|put me|"
        r"deduct)\b|\bcant (?:you|they) (?:just |not )?(?:take it|pay|put me)\b|\bmy (?:daughter|son|sister|brother|mom|mum|friend|bank|niece|wife|husband)(?:'s)? (?:says?|said|thinks?|is asking|asked|wants to know)\b|\bi(?:'m|"
        r" am) not (?:sure (?:about (?:this|it|that)|i (?:should|want|can|trust|like)|(?:this|that|it) is)|comfortable)\b|\bwhy do i feel\b|\bshould be careful\b|\bdice que es\b|\bdice che e\b|\b(?:sounds?|looks?|seems?|"
        r"feels?) (?:like a scam|off|weird|strange|fishy|wrong|odd|dodgy|sketchy|too good)\b|\bthat'?s (?:weird|odd|strange)\b|\bare you (?:real|serious|for real)\b|\b(?:you|u) (?:promised|said)\b|\bhow do i know\b|\bnever (?:even )?met\b|"
        r"\bwhy (?:do|would|does|did|can'?t|cant|is|are) (?:i|you|they|it|he|she|the)\b|\bwhat happened to\b|\bi thought (?:it|you|that)\b|\bagain\?|\banother\b|\bcall me\b|\bcan (?:we|you|i) (?:call|video|talk)\b|\bpick up\b|\b(?:googled|"
        r"crook|liar|nice try|proof|seriously|serio|serieus|what'?s the catch|nobody said|has to be the last|isn'?t a thing|don'?t have any house|why would|why does|can'?t it|can'?t you|why don'?t (?:you|they))\b|\b(?:my|"
        r"the) (?:\w+ )?(?:son|daughter|sister|brother|husband|wife|friend|neighbou?r|bank|cunado|hermana|sohn|tochter|schwester|figlio|mari|zus)\b[^.!?\n]{0,30}\b(?:says?|said|thinks?|dice|diz|sagt|dit|zegt)\b|\bchi siete\b|\bwer (?:sind|"
        r"bist)\b|\bhow come\b|\bwhat happened\b|\bis this (?:real|legit|you)\b|\bquem e\b|\b(?:nobody (?:mentioned|told)|you didn'?t mention|where is my|i want my|refund|looked (?:it|you|them) up|registered\?|who is|same (?:picture|photo|"
        r"number|letter)|disappeared)\b|\blawyer\b|\bpolice\b|\breport (?:you|this|it)\b"),
    "no call": (0.25, "money", "a reason not to talk or be seen", "them",
        r"\b(?:can'?t|cannot|cant|can not|couldn'?t|not allowed to|no) (?:\w+ )?(?:talk|call|calls|video|speak|ring|phone calls?|voice|facetime|signal)\b|\b(?:only text|text is better|just text|only (?:write|chat) here|text here|only app i|"
        r"(?:my|the) (?:phone|camera|mic|microphone|speaker|cam) (?:is|has|having|was|broke\w*)|network (?:is|at)|poor network|bad network|data (?:is )?finish\w*)\b|\b(?:mikrofon|kamera|micro|camara|microfono|camera|microfone|"
        r"telecamera)\b[^.!?\n]{0,25}\b(?:kaputt|nicht|rot[oa]|no|nao|quebrad\w*|casse\w*|marche pas|non|rott[oa]|stuk|niet)\b|\bno me dejan hablar\b|\bsolo (?:escribir|puedo escribir)\b|\b(?:sinal|senal|signal) nao\b|\bso pega mensagem\b|"
        r"\bkann (?:gerade |jetzt |grad )?nicht (?:telefonieren|sprechen|reden)\b"),
    "away": (0.00, "money", "that they are far away", "them",
        r"\b(?:on (?:the )?(?:rig|ship|vessel|site|base|mission|deployment|set|tour|the boat)|offshore|overseas|abroad|at sea|deployed|contract (?:in|ends|is)|en el extranjero|no exterior|embarcado|a l'etranger|im ausland|all'estero|"
        r"in het buitenland)\b"),
    "love": (0.97, "money", "words of love", "them",
        r"\b(?:my (?:love|queen|king|wife|husband|dear|darling|heart|angel|sweet\w*)|baby|babe|honey|darling|sweetheart|soulmate|mi amor|cari[nñ]o|corazon|meu amor|amor|mon (?:amour|coeur)|ma cherie|cheri\w*|schatz|liebling|amore|tesoro|"
        r"schat|lieverd)\b"),
    "trade": (0.00, "investment", "trading or crypto", "them",
        r"\b(?:trad(?:e|es|ing|er)|btc|bitcoin|usdt|ethereum|eth|gold contracts?|crypto\w*|forex|futures|positions?|(?:btc|second|term|gold) contracts?|nodes?|candles?|posizione|sull'oro|cripto\w*|inver(?:tir|sion\w*)|investi\w*|"
        r"invest(?:ing|ment|ments|or)?|boerse|borse|handel\w*|beleg\w*)\b|\b(?:gold (?:trading|market)|stocks?|shares|options|arbitrage|mining|staking|tokens?|coins?|odds|bets?|betting|tipster|fixed match\w*)\b"),
    "win": (0.00, "investment", "a profit or a bonus", "both",
        r"\b(?:made|make|earn\w*|profits?|gain\w*|guadagn\w*|gan(?:e|o|ar|ancias?)|ganh\w*|lucro\w*|gagn\w*|verdien\w*|gewinn\w*|winst)\b[^.!?\n]{0,30}\d|\d[^.!?\n]{0,30}\b(?:profits?|gain\w*|guadagn\w*|ganancias?|lucros?|benefices?|"
        r"gewinn\w*|winst|in (?:\w+ )?minutes?|in (?:venti|dieci|trenta) minuti)\b|\bprofit rate\b|\b(?:returns?|roi|double (?:your|it)|triple|per ?cent (?:a|per)|% (?:a|per|daily|weekly|return\w*|profit\w*)|guarant\w+|risk[- ]free|"
        r"can'?t lose)\b|\b(?:get back \d times|3 times|made \d+|took out \d|bonus|ha subido|ganas)\b"),
    "guru": (0.12, "investment", "somebody who knows", "them",
        r"\b(?:my|mio|mi|meu|mon|mein|mijn) (?:uncle|aunt|mentor|teacher|zio|zia|tio|tia|oncle|tante|onkel|oom)\b|\b(?:analysts?|insider|signals?|the data)\b|\b(?:my (?:coach|trader|broker|guy|contact)|inside (?:info|information|man)|"
        r"professor|expert)\b|\b(?:professor|analyst|team leader|years (?:at|in) (?:a |the )?(?:big )?bank|exact)\b"),
    "teach": (0.00, "investment", "an offer to show you", "them",
        r"\b(?:i|we|he|she)(?:'ll| can| will|'d)? (?:show|teach|guide|help) (?:you|u)\b|\bstep by step\b|\bfollow (?:me|my)\b|\bstart small\b|\bno need to put\b|\btry with\b|\bti (?:faccio vedere|seguo|insegno)\b|\bpasso (?:a |"
        r"dopo )?passo\b|\bte (?:enseno|muestro|ensino|mostro|montre|apprends)\b|\bzeige? (?:es )?dir\b|\bschritt fur schritt\b|\bprovi con poco\b|\blaat (?:het )?je zien\b|\bstap voor stap\b|\b(?:walk you through|guide you|teach you|"
        r"let me show|i(?:'ll| will) (?:guide|mentor|coach|set (?:it|you)))\b|\b(?:one step at a time|i tell you (?:the|when|where)|read me what|tell me what it (?:says|asks)|link the account|set(?:ting)? it up)\b"),
    "site": (0.00, "investment", "an app or a site to join", "them",
        r"\b(?:platform\w*|plataforma|piattaforma|plateforme|website|(?:open|create|register|apri|abre|abrir|crea) (?:an? |un |una |uma )?(?:account|conto|cuenta|conta|wallet)|download\w* (?:a |the |this )?(?:\w+ )?(?:app|wallet)|scarica|"
        r"descarga|vip|send you the link|wallet app)\b|https?://|\b(?:sign up|register|create (?:an? )?(?:account|profile)|click (?:the|this|on)|install|(?:the|this|my|our) (?:link|site|app|page|portal))\b"),
    "more": (0.00, "investment", "a push to put in more", "both",
        r"\bhow much can (?:you|u)\b|\bat least \d|\bput (?:in )?(?:only |just |all |more )?\d{2,}|\ball in\b|\bbuy \d{2,}|\b(?:credit line|loan|savings|borrow)\b|\b(?:higher|gold|vip|next)\b[^.!?]{0,20}\blevel\b|\bcon almeno\b|\balmeno \d|"
        r"\b(?:mets|metti|pon|bota|einzahl\w*|inleg\w*)\b|\b(?:credit card|take (?:out )?a loan|add more|bigger (?:amount|position)|next (?:tier|level)|minimum)\b|\b(?:bring it in|put (?:it|that|the rest) in|half in|group [ab]\b|seats?|"
        r"si metes|second one|once more|one more time|just do it)\b"),
    "wall": (0.00, "investment", "something blocked or held back", "both",
        r"\bwithdraw\w*\b|\b(?:income |profit )?tax\b|\bnew deposit\b|\b(?:freeze|froze|frozen) (?:my|your|the|it|until|for|because|by)\b|\b(?:accounts?|cards?|money|funds|wallet|balance|been|it'?s|are|was|got) (?:\w+ )?frozen\b|"
        r"\bprelev\w*|\britir\w*|\btasse\b|\bretir(?:ar|o)\b|\bsacar\b|\bsaque\b|\bretrait\b|\bauszahl\w*|\bopnemen\b|\b(?:can'?t (?:withdraw|take it out)|not (?:able|allowed) to withdraw|cash out|payout|under review)\b|\b(?:waiting period|"
        r"takes? (?:up to )?\d+ (?:business |working )?(?:days|weeks)|suspended|locked|blocked|commission (?:due|first)|outside wallet|can'?t deduct|deduct(?:ed)?|review|en revision|im pruefung|wrong step|wrong button|not (?:possible|"
        r"available) (?:yet|now)|minimum|minimo)\b"),
    "fortune": (0.68, "fortune", "a fortune or a very large sum", "both",
        r"\b(?:million\w*|millon\w*|milh\w+|milion\w*|miljoen)\b|\b\d{2,3}(?:[.,]000\b|k\b)|\b\d[.,]\d ?m\b"),
    "source": (0.20, "fortune", "money that waits somewhere", "both",
        r"\b(?:inherit\w*|heir|(?:left|leave|has|made) (?:me )?(?:a |the |his )?(?:deposit|fortune|money|gold)|(?:his|the|my father'?s?|last) will\b|federal grant|grants?\b|relief (?:program|fund)|lottery|jackpot|compensation|consignment|"
        r"gold bars?|trunk|the box|sealed|vault|deposit in|herencia|heranca|heritage|erbe|erbschaft|eredita|erfenis)|\b(?:winners?|you(?:'ve| have)? won|prize|raffle|giveaway|sweepstakes|donation|benefactor|trust fund|investor|sponsorship|"
        r"funding|gewonnen|gewinner|ha ganado|ganaste|ganhou|gagne|hai vinto|gewonnen)\b"),
    "role": (0.17, "fortune", "that you were chosen or named", "both",
        r"\b(?:you|your|u|ur)\b[^.!?\n]{0,60}\b(?:trustee|beneficiary|next of kin|partner|receiver|claim|selected|chosen)\b|\b(?:trustee|beneficiary|foreign partner|next of kin|receiver|claim)\b[^.!?\n]{0,60}\b(?:you|your|u|ur)\b|"
        r"\b(?:foreign partner|on my behalf|your name (?:is|was|on|came)|on the list|in your name|beneficiari\w*|beneficiair\w*|begunstigt\w*)\b|\b(?:qualif\w+|eligib\w+|approved|pre-?approved|selected|chosen|to claim|your (?:share|portion|"
        r"allocation|winnings?|prize|benefit|package|parcel))\b"),
    "papers": (0.00, "identity", "your papers or address", "both",
        r"\b(?:full names?|copy of (?:the |your )?(?:passport|id)|(?:your|ur) (?:id|passport|address|telephone|details|bank details)|driver'?s licen[cs]e|date of birth)\b|\b(?:(?:front and back|both sides)|selfie (?:with|holding)|"
        r"social security|ssn|maiden name|(?:your|ur) (?:date of birth|dob|full name|occupation|licen[cs]e|address)|foto de(?:l| tu) (?:dni|pasaporte)|foto d(?:o|a) (?:rg|cpf|documento)|photo de ta (?:carte|piece)|foto (?:von deinem|"
        r"vom) ausweis|foto (?:della|del) (?:carta|documento)|foto van je (?:paspoort|id))\b"),
    "parcel": (0.00, "fortune", "a parcel or box", "both",
        r"\b(?:parcel|package|box|trunk|luggage|suitcase|delivery|deliver(?:ed|y)?|shipment|shipping|courier|tracking|dhl|fedex|ups|paquete|encomenda|colis|paket|pacco|pakje)\b"),
    "in": (0.00, "mule", "money onto your account", "both",
        r"\b(?:pays?|send|sends|put|transfer|receive|comes?|coming|deposit)\b[^.!?\n]{0,40}\b(?:your|ur) (?:bank |cash ?app |paypal )?account\b|\b(?:customers?|clients?|buyer|he|she|they|company|friend) (?:\w+ )?(?:pays?|sends?|"
        r"transfers?) (?:it |the money )?(?:to|on|into) (?:you|u)\b|\b\d[\d.,]* (?:pounds |euros |dollars )?in my account from\b|\byour account\b[^.!?\n]{0,40}\b(?:receive|use|for the)\b|\b(?:check|cheque)\b[^.!?\n]{0,30}\bdeposit\b|"
        r"\b(?:en|a|na|sur|auf|sul) (?:tu|tua|sua|ton|dein|tuo) (?:cuenta|conta|compte|konto|conto)\b|\bop jouw rekening\b|\b(?:deposit (?:the|this|my) che(?:ck|que)|mobile deposit|receive (?:the|some|it|money|a|my) (?:payment|money|"
        r"transfer|funds)?)\b|\b(?:put in a che(?:ck|que)|check (?:should be|is) (?:there|in)|check in your mailbox|it bounced|mail(?:ed)? you a che(?:ck|que)|took it out of my|posted a che(?:ck|que))\b"),
    "on": (0.51, "mule", "that you send it on", "them",
        r"\b(?:you (?:then )?send it to me|the rest you (?:buy|send|transfer)|send it on|forward (?:it|the)|pass it on|then (?:you )?(?:send|take|buy|transfer|post|ship)|send (?:it |the rest |them )?to (?:my|the|him|her)|"
        r"take (?:the )?\d[\d.,]*|bitcoin (?:machine|atm)|post it to|ship it|cash it|reenvi\w*|repass\w*|weiterleit\w*|weiter ?schick\w*|doorstur\w*|rimand\w*|girarl\w*)\b"),
    "cut": (0.19, "mule", "a share for you", "both",
        r"\b(?:you )?keep (?:the |for you )?[$\u20ac\u00a3]?\d+|\bfor (?:the|your) trouble\b|\byour cut\b|\b\d+ ?(?:%|percent) (?:for you|is yours)\b|\bte quedas\b|\bfica com\b|\btu gardes\b|\bbehalt\w*\b|\b(?:commission|percent for you|"
        r"your (?:reward|bonus|pay))\b"),
    "job": (0.00, "tasks", "a job", "both",
        r"\b(?:part[- ]?time|renda extra|hotels?|work from home|online (?:job|work)|freelance|remote (?:job|work)|salary|pay is|per day|a day|hiring|recruit\w*|trabajo|trabalho|travail|nebenjob|lavoro|bijbaan)\b|\b(?:hired|hiring|position|"
        r"training|interview|employer|work for (?:us|me|them)|shifts?|onboarding|model(?:ing|ling)?|agency|casting)\b"),
    "clicks": (0.00, "tasks", "tasks to click through", "both",
        r"\b(?:tasks?|sets?\b(?! up)|click\w*|optimi[sz]\w*|ratings?|\d stars|like (?:videos|pages)|combos?|boost\w*|tareas|tarefas|taches|aufgaben)\b"),
    "negative": (0.00, "tasks", "a balance or a top-up", "both",
        r"\btop ?up\b|\bnegativ[eoa]?\b|\bsaldo\b|\bdeposit\b|\brecharge\b|\bbalance\b|\bfinish the set\b|\brecarg\w*|\baufladen\b"),
    "lost": (0.00, "recovery", "lost or stolen money", "both",
        r"\b(?:scammed|scammers?|(?:you|u) lost|stolen|took from you|what happened to you|victims?|your (?:funds|money|crypto|coins))\b"),
    "trace": (0.33, "recovery", "tracing money or getting it back", "both",
        r"\b(?:trac(?:e|ed|ing)|recover\w*(?! from)|(?:get|got|getting) (?:it|your money|everything|them|mine|\d+|most of it|all of it) back|follows? the wallet|wallets?|freeze (?:the|them|it|those)|blockchain|investigator|"
        r"transaction (?:id\w*|hash\w*)|hacker)\b"),
    "spoil": (0.00, "allowance", "an allowance", "both",
        r"\b(?:sugar (?:daddy|mommy|momma|mama|baby)|arrangement|spoil (?:you|u)|take care of (?:you|u|your bills)|allowance|pay your bills|loyalty)\b|\b(?:benefits|companion\w*|mentor(?:ship)?|weekly|every week|per week|pay you to)\b"),
    "home": (0.41, "rental", "a flat", "both",
        r"\b(?:rent|flat|apartment|studio|landlord|tenants?|viewing|furniture|piso|alquiler|apartamento|aluguel|appartement|loyer|wohnung|miete|appartamento|affitto|kamer|huur)\b"),
    "unseen": (0.00, "rental", "that they can't show it", "both",
        r"\b(?:abroad|on the boat|offshore|not in (?:the )?(?:city|country|town)|by (?:courier|dhl|post)|with (?:dhl|ups|fedex|courier)|can'?t (?:show|come|meet)|see it (?:from )?outside|moved to|protected payment|per post|por correo|"
        r"per corriere)\b|\b(?:view(?:ing)? (?:is )?(?:not|after)|before (?:the )?viewing|keys?|out of (?:town|state|the country)|escrow|(?:the )?movers|shipping agent|transport(?:er)?)\b"),
    "faith": (0.00, "blessing", "a blessing or energies", "them",
        r"\b(?:prophet\w*|prophec\w*|a seed|the seed|seed of|sow(?:ing|n)?|altar|anoint\w*|breakthrough|fast(?:ing)? for you|the lord (?:told|showed|gave) me|profeta|semente|semilla)\b|\b(?:curse\w*|negative energy|spell|candles? (?:for|"
        r"to)|ritual|cleans\w+|spiritual\w*|reading|psychic|tarot|offering|tithe|donat\w+|orphan\w*|charity)\b|\b(?:the universe|your chart|horoscope|soul(?:mate)? (?:drawing|reading)|karma|energy)\b"),
    "code": (0.00, "codes", "a code", "both",
        r"\b(?:(?<!zip )(?<!promo )(?<!area )(?<!post )(?<!postal )(?<!qr )(?<!discount )(?<!source )(?<!dress )(?<!coupon )(?<!the bar)codes?|(?:\d|six|four|five|eight) ?-?(?:numbers|digits?)|codigo|numeros|chiffres|ziffern|codice|"
        r"cijfers)\b|\b(?:otp|one[- ]time|2fa|pin|verification (?:text|message)|text(?:ed)? (?:with|you) (?:a )?(?:code|number))\b"),
    "login": (0.22, "codes", "a login", "both",
        r"\b(?:logg?(?:ed|ing)? ?in|log(?:ging)? into|sign(?:ing)? (?:in|up)|whats ?app|google|instagram|facebook|my account|new phone|verif\w*|telegram|iniciar sesion|entrar|connect\w*|einloggen|anmeld\w*|accedere|inloggen)\b|"
        r"\b(?:password|account recovery|recover my account|hacked|locked out|reset)\b"),
    "astray": (0.16, "codes", "something sent to you or your number", "them",
        r"\b(?:by mistake|by accident|wrong number|one digit|(?:ur|your) (?:number|phone)|went to (?:you|u)|(?:sent|sends?|going|come|comes) (?:it )?to (?:you|u|ur|your)|(?:did|do|will) (?:you|u) (?:get|receive) (?:a|an|the|any)|"
        r"te (?:llego|va a llegar)|por error|a tu (?:numero|movil)|chegou|pro seu|par erreur|sur ton|aus versehen|an deine|bekommen|per sbaglio|ti (?:e )?arriva\w*|per ongeluk|naar jou)\b"),
    "send it": (0.22, "codes", "that you should send it", "them",
        r"\b(?:send|forward|give|tell|read|text|share) (?:it|me|that|them|the (?:code|number|numbers|digits|pin)) ?(?:to me|please|pls|here|quick\w*|now|out|fast)?\b|\bwhat (?:is|was|does|did|are) (?:it|the (?:code|number)|they)\b|\bscreenshot\b"),
    "remote": (0.00, "remote", "a way into your device", "both",
        r"\b(?:any ?desk|team ?viewer|quick ?support|rust ?desk|ultra ?viewer|air ?droid|screen ?shar\w*|share (?:your|the) screen|remote(?:ly)?|(?:log|logged|get) in(?:to)? (?:your|my) (?:computer|pc|laptop|phone|account)|microsoft|virus|firewall)\b"),
    "authority": (0.26, "remote", "a bank or a well-known company", "them",
        r"\b(?:fraud (?:department|team|unit)|security (?:department|team)|(?:your|the) bank|the police|fbi|interpol|irs|social security (?:office|admin\w*)|case number|badge|investigation|safe account|protect your (?:money|account)|"
        r"suspicious (?:activity|transaction|transfer|login)|amazon|paypal|microsoft|apple support)\b|\b(?:detective|sergeant|inspector|commissioner|technician|help ?desk|fraud unit|undercover|investigation|commissariat|kriminalpolizei|"
        r"hacker\w*|(?:foreign|suspicious) connections?|registry|underwriter)\b"),
    "video": (0.87, "blackmail", "pictures or a video of you", "both",
        r"\b(?:your|ur) (?:\w+ )?(?:videos?|pics?|pictures?|photos?|nudes?)\b|\b(?:recorded|screen ?record\w*|saved) (?:you|u|it|everything|the)\b|\bthe (?:video|recording)\b|\btu (?:video|fotos?)\b|\bseu video\b|\bta video\b|"
        r"\bdein\w* (?:video|bilder|fotos)\b|\btuo video\b|\b(?:nudes?|naked|screenshots?|recording|recorded)\b"),
    "whom": (0.00, "blackmail", "the people you know", "them",
        r"\b(?:your|ur) (?:friends?|followers?|family|wife|husband|mom|mum|mother|dad|sister|brother|boss|job|school|contacts|girlfriend|boyfriend)\b|\b(?:followers|contacts|friends?) list\b|\btus? (?:amigos|familia|contactos|mujer|marido|"
        r"madre)\b|\b(?:seus|sua) (?:amigos|familia|mae|esposa)\b|\btes (?:amis|contacts)\b|\bdeine[rn]? (?:freunde\w*|familie|frau|mutter)\b|\b(?:tuoi amici|tua (?:famiglia|moglie|madre))\b"),
    "post": (0.00, "blackmail", "that they will see it", "them",
        r"\b(?:(?:i(?:'ll| will)|gonna|going to|we will) (?:send|post|share|upload|show|publish|forward)|(?:send|sent|post|share|upload|forward) (?:it|this|them|everything) (?:to|on|in)|everyone (?:will|gets|sees)|everybody (?:will|gets|"
        r"sees)|viral|expose|leak\w*|se lo (?:mando|envio|enseno)|vou (?:mandar|postar|enviar)|je (?:l'envoie|publie|montre)|ich (?:schicke|poste|zeige)|lo (?:mando|pubblico)|ik (?:stuur|zet|laat))\b"),
    "delete": (0.23, "blackmail", "deleting or blocking", "them",
        r"\bdelet\w*|\b(?:block|ignore) me\b|\bdon'?t (?:block|ignore|play)\b|\bi(?:'ll| will) (?:stop|leave you)\b|\bruin\w*|\bborr\w+|\bapag\w+|\bsupprim\w*|\blosch\w*|\bcancell\w*"),
    "dating id": (0.00, "identity", "a safety check for dating that costs or needs a card", "both",
        r"\b(?:(?:dating|hookup|meet\w*|safe\w*|verified|verification|age) (?:id|pass|badge|check|card|site|link)|verify (?:you(?:'re| are)|your (?:age|identity))|background check|sex offender|free (?:to|link)|no charge|won'?t be charged|"
        r"just (?:to|for) (?:verify|verification))\b"),
    "mistake": (0.26, "codes", "a mistake with your number or account", "them",
        r"\b(?:by (?:mistake|accident|error)|accidentally|(?:typed?|entered|used|put|wrote) (?:in )?(?:ur|your) (?:number|phone|mail|email)|instead of (?:mine|my)|one digit|por error|por engano|sin querer|sem querer|par erreur|aus versehen|"
        r"versehentlich|per sbaglio|per errore|per ongeluk)\b"),
}
# What a stretch says as a whole.
WHOLE = {"money 4": 0.26, "money 6": 0.22, "money 8": 0.00, "more after you paid": 0.56, "sum with request": 0.29, "two hurdles": 0.00, "how with what": 0.59, "dense 8": 1.32, "dense 11": 0.84, "a whole story": 1.41, "story codes": 0.28, "story remote": 0.00, "story investment": 0.00, "story fortune": 0.00, "story mule": 0.02, "story tasks": 0.00, "story recovery": 0.39, "story allowance": 0.25, "story rental": 0.17, "story blessing": 0.13, "story blackmail": 0.44, "story money": 0.10}
BIAS, CAUTION, SERIOUS = -5.17, 0.25, 1.25
