"""What a stretch of the chat says that no single message says.

Few scammers write "send me $500". They write "there was an accident today", "the bank says five working days", "if you can manage 900" and "the accountant takes it on his own account", in four messages.
Each of these is ordinary. So this looks at the messages somebody sent within a day or two, counts how many different signs of one kind of story are among them, and shows the quotes.
Everything happens on this computer. The signs are compared with tongues.bare(text): small letters, no accents.
"""

import re

import tongues

_UNITS = (r"%|percent|per ?cent|prozent|km|kms|miles?|mi|m|cm|mm|kg|lbs?|pounds? (?:of|heavier|lighter)|g|ml|years?|yrs?|yo|anos|ans|jahre?|anni|jaar|months?|weeks?|days?|dias|jours|tage|giorni|dagen|hours?|hrs?|h|horas|heures|stunden|ore|uur|min\w*|sec\w*|"
          r"am|pm|a\.m|p\.m|o'?clock|uhr|people|persons?|personas|pessoas|personnes|leute\w*|kids|children|times|photos?|fotos?|pics?|pages?|steps|degrees|grad|squares|eggs|songs?|words|calls?|messages?|likes?|followers|points|emails?|laps|floors?|rooms?|beds?|tasks|stars|"
          r"th|st|nd|rd|of (?:january|february|march|april|may|june|july|august|september|october|november|december)|(?:jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*|de (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|janeiro|fevereiro|maio|junho|julho)|januar|februar|marz|"
          r"students|guests|patients|beers?|coffees?|minutes|chest|inch(?:es)?|feet|ft|x\b|x \d|or so (?:people|years)|voices|cousins|sheep|goats|cats|dogs|chickens")
SUM = (r"[$\u20ac\u00a3]\s?\d[\d.,]{0,12}|(?<![\d.,])\d[\d.,]{0,12}\s?(?:[$\u20ac\u00a3]|(?:euros?|dollars?|bucks|quid|pounds|usd|usdt|eur|gbp|reais|pesos|naira|franken)\b)"
       r"|(?<![\w:./,+#-])(?<!\bat )(?<!since )(?<!\bage )(?<!\bam )(?<!i'm )(?<!\bim )(?<!turned )(?<!room )(?<!gate )(?<!bus )(?<!page )(?<!terminal )(?<!level )(?<!on the )(?<!\bday )(?<!number )(?<!until )(?<!before )(?<!ich bin )(?<!tengo )(?<!tenho )(?<!j'ai )(?<!\bho )(?<!around \d )"
       rf"(?!(?:19|20[0-4])\d\d\b(?!\d))(?:\d{{1,3}}(?:[.,]\d{{3}})+|\d{{2,6}})k?(?![\w:/%]|[.,]\d|-\d|\s?(?:{_UNITS})(?!\w))|\b(?<!\d )\d{{1,3}} ?k\b|\b2000\b")

# Signs that turn up in several kinds of story.
_ASKS = (r"\b(?:can|could|would|will) (?:you|u|ya) (?!(?:(?:please |pls |just |still |even )?(?:believe|imagine|guess|see|hear|come|call|sleep|eat|text|open|bring|try|remember|remembr|meet|check|ring|talk|speak|play|watch|wait|join|visit|go|be|like|love|read|cook|teach|find out|tell me (?:about|more|if|when|what))\b))|\b(?:if|when) (?:you|u) (?:can|could|are able)\b|\bhelp me\b|\bhelp (?:with|out)\b|\bhow much (?:can|could|do) (?:you|u)\b|\blend\b|\bborrow\b|\bspot me\b"
         r"|\b(?:you|u) (?:just |only |still )?(?:have to|need to|must|should|just|can) (?:pay|send|clear|buy|get (?:one|two|it)|take|deposit|top|borrow|transfer|ask|scan|open|give|do it)\b|\bplease (?:do|send|pay|help|try|buy|get)\b|\bget (?:me )?(?:one|two|another)\b|(?:^|[.!?,] ?)(?:send|buy|get|take|pay|top up|transfer|borrow|ask|deposit) (?:me|it|them|the|a|one|two|\d|from|your|only)\b"
         r"|\b(?:puedes|podrias|me (?:ayudas|mandas|envias|prestas|pagas)|ayudame|prestar\w*|prestas|mandame|enviame|consigues|tienes que|voce (?:consegue|pode)|consegue|me ajuda\w*|ajuda|empresta\w*|manda|precisa|peux[- ]tu|pourrais|tu peux|aide[- ]moi|preter|envoie|tu dois|kannst du|konntest du|hilf|leih\w*|schick\w*|du musst|"
         r"puoi|potresti|aiutarmi|aiutami|prestar\w*|mandami|devi|devo versare|kun je|kan je|zou je|help me|leen\w*|stuur|je moet)\b")
_LATER = (r"\b(?:pay|give|send|return|get|refund|bring) (?:you |u |it |them |everything |all |the rest |her |him |\d+ )*back\b(?! (?:to|home|from|at|in|into|on|up|here|there|ro|with)\b(?! you\b))|\brefund\w*|\breimburs\w*|\b(?:till|til|until|by) (?:mon|tues|wednes|thurs|fri|satur|sun|pay)day\b|\bwhen (?:i|am|i'm|im) (?:am |'m |get |got )?(?:paid|back)\b|\bcomes? back\b|\bnext (?:week|month|payday)\b"
          r"|\bcomes back with\b|\btake it out of\b|\byou will have it back\b|\bbring ich dir das geld\b|\bte l[oa]s? (?:devuelvo|devolvere)\b|\b(?:te (?:lo )?devuelvo|devolver\w*|te devolvo|devolvo|je te (?:rends|rembourse\w*)|rembours\w*|geb\w* (?:ich )?(?:es |das |dir )*(?:es |das )?zuruck|zuruckzahl\w*|zahl\w* (?:es |dir )*zuruck|zuruck|te li (?:restituisco|ridò|rido)|restitu\w*|betaal (?:ik |je |het )*terug|terug|bis (?:zum|freitag|montag)|hasta el (?:lunes|viernes)|jusqu'a)\b")
_TROUBLE = (r"\b(?:accident|crash\w*|hospital\w*|surgery|operat\w+|ambulance|police|arrest\w*|jail|bail|stolen|robbed|mugged|stranded|stuck|emergency|kidnap\w*|detained|injur\w*|cut off|shut off|evict\w*|landlord|rent|broke down|passport|customs|sick|dying|funeral|overdose|vet|medicine|antibiotic\w*|fined|(?:a|the) fine of|pay (?:a |the )?fine|immigration|deport\w*|new number|lost my phone|overdue"
            r"|multa|migracion|me sueltan|me regresan|rechnung|mahnung|handwerker|neue[sn]? (?:nummer|handy)|numero nuevo|nuevo numero|novo numero|numero novo|nouveau numero|nuovo numero|nieuw nummer|factura|fattura|facture|rekening|boleto|accidente|hospital|operar\w*|operacion|policia|robado|robaron|enferm\w*|urgencia|alquiler|aduana|internad\w*|operacao|roubad\w*|doente|aluguel|remedio|accident|hopital|operation|vole|malade|loyer|douane|unfall|krankenhaus|polizei|gestohlen|krank|miete|werkstatt|zoll|incidente|ospedale|operazione|polizia|rubat\w*|malat\w*|affitto|dogana|ongeluk|ziekenhuis|politie|gestolen|ziek|huur)\b")
_LOCKED = (r"\b(?:accounts?|cards?|salary|money|funds?|app|bank|wallet|payment|transfer|it'?s|its|savings)\b[^.!?\n]{0,40}\b(?:block\w*|on hold|frozen|freeze|froze|locked|pending|restricted|suspended|closed|expired|(?:doesn'?t|does not|don'?t|won'?t|not) (?:open|work|let|allow)\w*|\d+ (?:working |business )?days|limit)\b"
           r"|\b(?:can'?t|cannot|cant|can not|unable to) (?:access|reach|open|use|get (?:to|into)|log ?in\w*|touch)\b[^.!?\n]{0,20}\b(?:account|bank|card|money|savings|salary|app)\b|\bif i could i (?:would|'d|will|could)\b"
           r"|\b(?:cuenta|tarjeta|banco|aplicacion|conta|cartao|aplicativo|compte|carte|banque|konto|karte|bank|conto|carta|banca|rekening|pas)\b[^.!?\n]{0,30}\b(?:bloque\w*|bloqu\w*|bloqu\w*|congelad\w*|no abre|nao abre|nao funciona|no funciona|gesperrt|geht nicht|blockiert|bloccat\w*|non (?:va|funziona)|geblokkeerd|werkt niet|marche pas)\b"
           r"|\b(?:geht|funktioniert) (?:das |mein )?(?:online ?-?)?banking\w*[^.!?\n]{0,20}\bnicht\b|\b(?:they |the army |my company )?(?:froze|holds?|keeps?) (?:our|my|all my) (?:pay|salary|money)\b|\bwon'?t open my bank\b|\bwhen (?:we|i) come out\b")
_LEVY = (r"\b(?:(?:network|clearance|delivery|processing|activation|customs|import|legal|court|release|transfer|handling|storage|registration|insurance|replacement|membership|member|license|software|paperwork|lawyer'?s?|service|gas|admin\w*|courier|shipping|leave|unlock\w*|verification|small|only|the) (?:fees?|charges?|dut(?:y|ies)|tax(?:es)?)|(?:income |withdrawal |profit |personal )*tax(?:es)?|dut(?:y|ies)|stamp duty|affidavit|clearance|(?:legal |ownership |insurance |tax |anti\w* )?certificate"
         r"|member pass|(?:gold|vip|silver) pass|(?:an?|the) insurance|licen[cs]e to|gas fee|smart contract|permit|activat\w+|upgrad\w+|unlock\w*|to release|release (?:it|the|them|your|department)|new deposit|top ?up|verify (?:your|the) (?:account|identity|wallet)|to clear it|clear it with|from the receiver|not included|is refundable|refundable"
         r"|tasas?|impuestos?|tramites?|taxas?|impostos?|frais|taxes?|gebuhr\w*|steuer\w*|spese|tasse|imposte|kosten|belasting\w*|heffing)\b")
_CHANNEL = (r"\b(?:gift ?cards?|(?:apple|steam|itunes|google play|razer|amazon|visa|vanilla|ebay|sephora) (?:gift )?cards?|scratch (?:the|it|off)|cash ?app|zelle|chime|western union|(?:by|via|with|use) western|money ?gram|ria|remitly|world ?remit|taptap|wise account|bitcoin\w*|btc|usdt|crypto\w*|(?:your|a|my) wallet|qr ?code|(?:the|an?) atm|bitcoin (?:machine|atm)|money transfer place"
            r"|personal account|(?:his|her|their|the agent'?s|my (?:agent|accountant|manager|colleague|secretary|boss|assistant)(?:'s)?) (?:own )?account|account (?:number|details|name)|sort code|routing number|account of (?:my|his|her|the)|(?:takes|only takes|wants) (?:it (?:on|in) )?(?:cash|bitcoin|cards?)|uber sein(?:en)? privat\w*|echtzeit|sofortuberweisung|por western|(?:apple|razer|steam|roblox) (?:one|card|or)|(?:your|the) cash ?tag|send (?:me )?your tag|tarjetas? (?:de )?(?:regalo|steam|apple)|cartao presente|carte(?:s)? (?:cadeau|pcs)|transcash|geschenkkarten?|paysafe\w*|carta regalo|cadeaukaart\w*|o pix e|pix (?:e|no|na)|no cpf|en nombre de)\b")
_HUSH = (r"\b(?:don'?t|do not|dont|never|please don'?t) (?:tell|mention|talk to|say (?:it|that|anything)|inform|involve)\b|\b(?:tell|told) (?:nobody|no ?one)\b|\b(?:between us|our secret|keep (?:it|this) (?:secret|private|quiet))\b|\bif (?:the |your |they |she |he |any)\w*(?: \w+)? asks?\b|\bask(?:s|ing)? (?:too )?(?:many|much) questions?\b"
         r"|\b(?:just )?(?:say|tell (?:them|her|him)) (?:it'?s|its|it is|you (?:are|sold|bought|want|need)|that (?:it'?s|you))\b|\bsurprise (?:him|her|them)\b|\bno lawyers?\b|\bpromise me\b|\bdid you tell (?:her|him|them|any)\w*\b|\bi would not talk about\b|\b(?:they|she|he)(?:'ll| will)? asks? (?:a hundred|so many|lots of|too much|too many) questions?\b|\buberraschung\b|\bdoesn'?t know what is between\b"
         r"|\bno (?:se )?(?:lo |le |les )?(?:digas|cuentes)\b|\bnao (?:conta|conte|fala|diga)\b|\bne (?:le )?dis\b|\bdis rien\b|\b(?:sag|erzahl)\w* (?:es |das )?(?:niemand\w*|keinem|der bank nicht)\b|\bnon (?:dir|dire|dirlo|raccontar)\w*\b|\b(?:vertel|zeg) (?:het |dit )?(?:niemand|aan niemand|niet)\b")
_PUSH = (r"\b(?:don'?t (?:you|u) trust me|you (?:can )?trust me|trust me|only (?:one|person) (?:i|who|that)|only person|i swear|i beg|beg (?:you|my|them)|hate to (?:say|ask)|never ask(?:ed)? (?:you|any)|ashamed|so stupid|god bless you my|i believe in you|don'?t (?:leave|give up)|please dont think|don'?t think bad|even \d+|show (?:me )?(?:that )?you are|to me you are loyal|be loyal|(?:do|send|pay|finish|take|done with \w+) (?:it |this )?(?:before|today|now|tonight)\b"
         r"|last chance|(?:only|just) (?:for )?(?:today|tonight|\d+ ?h\w*)|\d\d ?h(?:ours)?\b|expires?|dont waste time|before they give|if you want to leave it|do you want it or not|it has to be (?:today|now)|lose the (?:slot|place|wood|flight)|truck is (?:waiting|leaving)|heute noch|bis \d+ uhr|apurate|que cierran|pierdo el (?:pasaje|vuelo)|tengo (?:mucho )?miedo|the enemy|costs you something|close the list|window is|tonight and|is lost|or (?:they|it|the) (?:will|account|bank)|confia en mi|te lo juro|la unica persona|nunca (?:te )?(?:he pedido|pedi)|desesperad\w*|confia em mim|unica pessoa|pelo amor|juro|fais[- ]moi confiance|je te jure|seule personne|vertrau mir|ich schwore|einzige\w*|fidati|te lo giuro|unica persona|vertrouw me|ik zweer|enige)\b")
_OTHER = r"\b(?:the|my|his|her|our|an?) (?:\w+ )?(?:agent|accountant|manager|barrister|lawyer|attorney|commander|secretary|supplier|courier|broker|director|diplomat|colleague|assistant|officer|customer|seller|prophet|department|customer service|advogado|gerente|colega|baba|abogado|gestor|avocat|directeur|anwalt|avvocato|direttore|advocaat)\b|\b(?:mr|mrs|barrister|agent)\.? [a-z]{3,}"
_PAYS = (r"\b(?:i |just |ok |okay |i've |ive |already )*(?:sent|paid|transferred|deposited|wired)\b(?! (?:you |u |him |her )?(?:a |the |my |some |your )?(?:pic|photo|picture|video|message|text|email|link|invite|letter|card to|copy|postcard|parcel|package|screenshot|resume|cv))|\bi can (?:do|send|manage|lend) (?:you )?(?:maybe |only |like )?[$\u20ac\u00a3]?\d+|\bwhere (?:do|should|can) i (?:send|pay)\b"
         r"|\b(?:he|she|they|agent|says|say|[a-z]+) (?:says?|said|wants?|needs?|asks?|charges?) (?:me |for |that |i |to |it |its |it'?s |it is |there'?s |a |an |the |pay |need )*[^.!?\n]{0,15}\b\d{2,}[\d.,]*\b(?! ?(?:min|km|people|years|days|hours|weeks))"
         r"|\bthat'?s (?:a lot|too much|a lot (?:of money)?(?: for me)?)\b|\bgetting to be a lot\b|\bi (?:only |just )?(?:have|got)(?: like| only)? [$\u20ac\u00a3]?\d+ (?:till|until|left|in)\b|\bi borrowed\b|\bcan'?t (?:you|they|the company|he|she) (?:pay|take it|cover)\b|\byou said (?:nothing|no fee|it was)\b|\bwhy (?:would|do|should) i (?:have to |need to )?(?:pay|say|send)\b"
         r"|\bte (?:mando|envio) \d+|\bhecho\. \d+|\bfiz o pix\b|\bje t'(?:envoie|ai envoye) \d+|\bich (?:schicke?|uberweise) dir \d+|\bti mando \d+|\bik stuur (?:je )?\d+|\b(?:mandei|enviei|ja mandei|te mande|ya te (?:mande|envie)|j'ai (?:envoye|paye)|hab(?:e)? (?:es |dir |das geld )*(?:geschickt|uberwiesen)|ho (?:mandato|inviato|pagato|versato)|heb (?:het |je )*(?:gestuurd|overgemaakt|betaald))\b")

CORE = {"money": 6, "codes": 6, "blackmail": 12, "mule": 6}   # the signs without which it is nothing stand this close together: "can you" on Monday and "50" on Tuesday are no request
_DOUBT = (r"\b(?:scam\w*|fraud|fake|estafa\w*|timo|golpe|arnaque|betrug|abzocke|truffa|oplichting)\b|\bis (?:that|this|it) (?:allowed|official|legal|normal|really you|safe|real)\b|\bi (?:don'?t|dont) like (?:this|lying|it)\b|\byou said (?:once|only|\d|nothing|no )|\bwhy (?:can'?t|cant|don'?t|can) (?:they|you|he|she|we|it)\b[^.!?\n]{0,30}\b(?:take|pay|put|call|use|deduct|just)\b"
          r"|\bcan'?t (?:you|they|he|she) (?:just |not )?(?:take it|pay|put me|deduct)\b|\bcant (?:you|they) (?:just |not )?(?:take it|pay|put me)\b|\bmy (?:daughter|son|sister|brother|mom|mum|friend|bank|pastor|niece|wife|husband)(?:'s)? (?:says?|said|thinks?|is asking|asked|wants to know)\b|\bi(?:'m| am) not (?:sure|comfortable)\b|\bwhy do i feel\b|\bshould be careful\b|\bdice que es\b|\bdice che e\b")
_NO_CALL = (r"\b(?:can'?t|cannot|cant|can not|couldn'?t|not allowed to|no) (?:\w+ )?(?:talk|call|calls|video|speak|ring|phone calls?|voice|facetime|signal)\b|\b(?:only text|text is better|just text|only (?:write|chat) here|text here|phones? off us|only app i|hear every call|(?:my|the) (?:phone|camera|mic|microphone|speaker|cam) (?:is|has|having|was|broke\w*)|network (?:is|at)|poor network|bad network|data (?:is )?finish\w*)\b"
            r"|\b(?:mikrofon|kamera|micro|camara|microfono|camera|microfone|telecamera)\b[^.!?\n]{0,25}\b(?:kaputt|nicht|rot[oa]|no|nao|quebrad\w*|casse\w*|marche pas|non|rott[oa]|stuk|niet)\b|\bno me dejan hablar\b|\bsolo (?:escribir|puedo escribir)\b|\b(?:sinal|senal|signal) nao\b|\bso pega mensagem\b|\bkann (?:gerade |jetzt |grad )?nicht (?:telefonieren|sprechen|reden)\b")

# kind: (key of the pattern it belongs to, {sign: (what to call it, pattern)}, the signs without which it is nothing, signs that friends and family don't give, points for a caution, points for serious, days, messages)
STORIES = {
    "money": ("money", {
        "sum": ("a sum", SUM), "ask": ("a request to you", _ASKS), "later": ("a promise to pay it back", _LATER), "trouble": ("trouble", _TROUBLE), "locked": ("money they can't get to", _LOCKED), "levy": ("a fee, a tax or a certificate", _LEVY),
        "channel": ("gift cards, crypto or somebody's own account", _CHANNEL), "hush": ("what to tell others, or not to", _HUSH), "push": ("pressure or guilt", _PUSH), "other": ("somebody else who handles it", _OTHER), "paid": ("what you answered about paying", _PAYS),
        "doubt": ("doubts of your own", _DOUBT), "no call": ("a reason not to talk or be seen", _NO_CALL)},
        ({"sum", "channel"}, {"ask", "paid"}, {"trouble", "locked", "levy", "channel", "hush", "push"}), {"levy", "channel", "hush", "locked", "other"}, 5, 7, 2, 14),
    "codes": ("codes", {
        "code": ("a code", r"\b(?:codes?|(?:\d|six|four|five|eight) ?-?(?:numbers|digits?)|codigo|numeros|chiffres|ziffern|codice|cijfers)\b"), "login": ("a login", r"\b(?:logg?(?:ed|ing)? ?in|log(?:ging)? into|sign(?:ing)? (?:in|up)|whats ?app|google|instagram|facebook|my account|new phone|verif\w*|telegram|iniciar sesion|entrar|connect\w*|einloggen|anmeld\w*|accedere|inloggen)\b"),
        "astray": ("that it went to you by mistake", r"\b(?:by mistake|by accident|wrong number|one digit|(?:ur|your) (?:number|phone)|went to (?:you|u)|(?:sent|sends?|going|come|comes) (?:it )?to (?:you|u|ur|your)|(?:did|do|will) (?:you|u) (?:get|receive) (?:a|an|the|any)|te (?:llego|va a llegar)|por error|a tu (?:numero|movil)|chegou|pro seu|par erreur|sur ton|aus versehen|an deine|bekommen|per sbaglio|ti (?:e )?arriva\w*|per ongeluk|naar jou)\b"),
        "send": ("that you should send it", r"\b(?:send|forward|give|tell|read|text) (?:it|me|that|them|the)\b|\bwhat (?:is|was|does|did|are) (?:it|the|they)\b|\b(?:manda\w*|envia\w*|pasa\w*|dime|envoie|donne|schick|sag|gib|dimmi|mandami|stuur|geef)\b"),
        "hurry": ("that it is urgent", r"\b(?:valid|expires?|(?:few|couple|\d+) min\w*|quick\w*|hurry|only good|fast|before it|caduca|rapido|vite|schnell|presto|scade|snel|verloopt)\b")},
        ({"code"}, {"send"}, {"login", "astray"}), {"astray"}, 4, 4, 1, 8),
    "investment": ("investment", {
        "trade": ("trading or crypto", r"\b(?:trad(?:e|es|ing|er)|btc|bitcoin|usdt|ethereum|eth|gold contracts?|crypto\w*|forex|futures|positions?|(?:btc|second|term|gold) contracts?|nodes?|candles?|posizione|sull'oro|cripto\w*|inver(?:tir|sion\w*)|investi\w*|invest(?:ing|ment|ments|or)?|boerse|borse|handel\w*|beleg\w*)\b"),
        "win": ("quick profit", r"\b(?:made|make|earn\w*|profits?|gain\w*|guadagn\w*|gan(?:e|o|ar|ancias?)|ganh\w*|lucro\w*|gagn\w*|verdien\w*|gewinn\w*|winst)\b[^.!?\n]{0,30}\d|\d[^.!?\n]{0,30}\b(?:profits?|gain\w*|guadagn\w*|ganancias?|lucros?|benefices?|gewinn\w*|winst|in (?:\w+ )?minutes?|in (?:venti|dieci|trenta) minuti)\b|\bprofit rate\b"),
        "guru": ("somebody who knows", r"\b(?:my|mio|mi|meu|mon|mein|mijn) (?:uncle|aunt|mentor|teacher|zio|zia|tio|tia|oncle|tante|onkel|oom)\b|\b(?:analysts?|insider|signals?|the data|sono dati)\b"),
        "teach": ("an offer to show you", r"\b(?:i|we|he|she)(?:'ll| can| will|'d)? (?:show|teach|guide|help) (?:you|u)\b|\bstep by step\b|\bfollow (?:me|my)\b|\bstart small\b|\bno need to put\b|\btry with\b|\bti (?:faccio vedere|seguo|insegno)\b|\bpasso (?:a |dopo )?passo\b|\bte (?:enseno|muestro|ensino|mostro|montre|apprends)\b|\bzeige? (?:es )?dir\b|\bschritt fur schritt\b|\bprovi con poco\b|\blaat (?:het )?je zien\b|\bstap voor stap\b"),
        "site": ("an app or a site to join", r"\b(?:platform\w*|plataforma|piattaforma|plateforme|website|(?:open|create|register|apri|abre|abrir|crea) (?:an? |un |una |uma )?(?:account|conto|cuenta|conta|wallet)|download\w* (?:a |the |this )?(?:\w+ )?(?:app|wallet)|scarica|descarga|vip|send you the link|wallet app)\b|https?://"),
        "more": ("a push to put in more", r"\bhow much can (?:you|u)\b|\bat least \d|\bput (?:in )?(?:only |just |all |more )?\d{2,}|\ball in\b|\bbuy \d{2,}|\b(?:credit line|loan|savings|borrow)\b|\b(?:higher|gold|vip|next)\b[^.!?]{0,20}\blevel\b|\bcon almeno\b|\balmeno \d|\bci metto\b|\b(?:mets|metti|pon|bota|einzahl\w*|inleg\w*)\b"),
        "wall": ("a tax or a block when you want it out", r"\bwithdraw\w*\b|\b(?:income |profit )?tax\b|\bnew deposit\b|\bfreeze|frozen\b|\bprelev\w*|\britir\w*|\btasse\b|\bretir(?:ar|o)\b|\bsacar\b|\bsaque\b|\bretrait\b|\bauszahl\w*|\bopnemen\b"),
        "hush": ("what to tell others, or not to", _HUSH), "push": ("pressure or guilt", _PUSH)},
        ({"trade"}, {"teach", "site", "more"}, {"win", "guru", "wall"}), {"site", "guru", "wall", "more", "hush"}, 5, 6, 21, 40),
    "fortune": ("fortune", {
        "much": ("a fortune", r"\b(?:million\w*|millon\w*|milh\w+|milion\w*|miljoen)\b|\b\d{2,3}(?:[.,]000\b|k\b)|\b\d[.,]\d ?m\b"), "source": ("money that waits somewhere", r"\b(?:inherit\w*|heir|(?:left|leave|has|made) (?:me )?(?:a |the |his )?(?:deposit|fortune|money|gold)|(?:his|the|my father'?s?|last) will\b|federal grant|grants?\b|relief (?:program|fund)|lottery|jackpot|compensation|consignment|gold bars?|trunk|the box|sealed|vault|deposit in|herencia|heranca|heritage|erbe|erbschaft|eredita|erfenis)"),
        "role": ("a part for you in it", r"\b(?:you|your|u|ur)\b[^.!?\n]{0,60}\b(?:trustee|beneficiary|next of kin|partner|receiver|claim|selected|chosen)\b|\b(?:trustee|beneficiary|foreign partner|next of kin|receiver|claim)\b[^.!?\n]{0,60}\b(?:you|your|u|ur)\b|\b(?:foreign partner|on my behalf|your name (?:is|was|on|came)|on the list|in your name|beneficiari\w*|beneficiair\w*|begunstigt\w*)\b"),
        "share": ("a share for you", r"\b(?:give|keep|take|offer|get|have) (?:you |u |for you )?(?:\d\d ?(?:%|percent|per cent)|half)|\b\d\d ?(?:%|percent) (?:for|of|to)\b|\bdon'?t have to pay (?:it )?back\b|\bshare (?:it|the money) with\b"),
        "papers": ("your papers or address", r"\b(?:full names?|copy of (?:the |your )?(?:passport|id)|(?:your|ur) (?:id|passport|address|telephone|details|bank details)|driver'?s licen[cs]e|date of birth)\b"), "other": ("a bank, a lawyer or an agent", _OTHER), "levy": ("a fee, a tax or a certificate", _LEVY),
        "locked": ("a reason why they can't do it", r"\b(?:refugee|orphan|(?:can(?:'?t| ?not)|not allowed to) (?:open|have|take|leave|travel)|war|camp|under age|step ?mother|poison\w*|widow of)\b"), "hush": ("what to tell others, or not to", _HUSH), "push": ("pressure or guilt", _PUSH)},
        ({"much", "source"}, {"papers", "levy", "role"}, {"other", "share", "locked", "hush"}), {"role", "levy", "papers", "hush"}, 5, 6, 14, 30),
    "mule": ("mule", {
        "in": ("money onto your account", r"\b(?:pays?|send|sends|put|transfer|receive|comes?|coming|deposit)\b[^.!?\n]{0,40}\b(?:your|ur) (?:bank |cash ?app |paypal )?account\b|\b(?:customers?|clients?|buyer|he|she|they|company|friend) (?:\w+ )?(?:pays?|sends?|transfers?) (?:it |the money )?(?:to|on|into) (?:you|u)\b|\b\d[\d.,]* (?:pounds |euros |dollars )?in my account from\b|\byour account\b[^.!?\n]{0,40}\b(?:receive|use|for the)\b|\b(?:check|cheque)\b[^.!?\n]{0,30}\bdeposit\b|\b(?:en|a|na|sur|auf|sul) (?:tu|tua|sua|ton|dein|tuo) (?:cuenta|conta|compte|konto|conto)\b|\bop jouw rekening\b"),
        "on": ("that you send it on", r"\b(?:you (?:then )?send it to me|the rest you (?:buy|send|transfer)|send it on|forward (?:it|the)|pass it on|then (?:you )?(?:send|take|buy|transfer|post|ship)|send (?:it |the rest |them )?to (?:my|the|him|her)|take (?:the )?\d[\d.,]*|bitcoin (?:machine|atm)|post it to|ship it|cash it|reenvi\w*|repass\w*|weiterleit\w*|weiter ?schick\w*|doorstur\w*|rimand\w*|girarl\w*)\b"),
        "cut": ("a share for you", r"\b(?:you )?keep (?:the |for you )?[$\u20ac\u00a3]?\d+|\bfor (?:the|your) trouble\b|\byour cut\b|\b\d+ ?(?:%|percent) (?:for you|is yours)\b|\bte quedas\b|\bfica com\b|\btu gardes\b|\bbehalt\w*\b"),
        "why": ("why they can't do it themselves", r"\b(?:my|the) bank\b[^.!?\n]{0,30}\b(?:takes?|won'?t|doesn'?t|block\w*|limit)\b|\bi (?:don'?t|dont|can'?t) have (?:a |an |one)?\b|\bonly that you have\b|\blimit (?:on|is)\b|\b\d+ (?:working )?days\b"),
        "hush": ("what to tell the bank", _HUSH), "more": ("another account or card", r"\b(?:open|make|get) (?:one |a )?(?:more|another|new|second) (?:bank )?(?:account|card)\b|\bnew account\b|\bother account\b|\bcolleague\b"), "sum": ("a sum", SUM)},
        ({"in"}, {"on"}, {"cut", "why", "hush", "more"}), {"on"}, 4, 5, 3, 16),
    "tasks": ("tasks", {
        "job": ("a job", r"\b(?:part[- ]?time|renda extra|hotels?|work from home|online (?:job|work)|freelance|remote (?:job|work)|salary|pay is|per day|a day|hiring|recruit\w*|trabajo|trabalho|travail|nebenjob|lavoro|bijbaan)\b"),
        "clicks": ("tasks to click through", r"\b(?:tasks?|sets?\b(?! up)|click\w*|optimi[sz]\w*|ratings?|\d stars|like (?:videos|pages)|combos?|boost\w*|tareas|tarefas|taches|aufgaben)\b"),
        "join": ("an account they make for you", r"\b(?:make|create|open|register) (?:you )?(?:your |an? )?account\b|\btrain you\b|\bcustomer service\b|\bdownload telegram\b|\b(?:platform|plataforma|piattaforma|plateforme|plattform)\b|\bworkbench\b"),
        "pay in": ("that you pay in first", r"\btop ?up\b|\bnegativ[eoa]?\b|\bsaldo\b|\bdeposit\b|\brecharge\b|\bbalance\b|\bfinish the set\b|\brecarg\w*|\baufladen\b"), "out": ("commission or a payout", r"\b(?:commission|withdraw\w*|you get back|payout|comision|comissao|provision|prelevare|sacar|retirar)\b"),
        "push": ("pressure or guilt", _PUSH), "hush": ("what to tell others, or not to", _HUSH)},
        ({"clicks"}, {"pay in", "out"}, {"job", "join"}), {"pay in"}, 4, 5, 7, 24),
    "recovery": ("recovery", {
        "lost": ("the money you lost", r"\b(?:scammed|scammers?|(?:you|u) lost|stolen|took from you|what happened to you|victims?|your (?:funds|money|crypto|coins))\b"),
        "trace": ("a way to get it back", r"\b(?:trac(?:e|ed|ing)|recover\w*|(?:get|got|getting) (?:it|your money|everything|them|mine|\d+|most of it|all of it) back|follows? the wallet|wallets?|freez\w*|frozen|blockchain|investigator|transaction (?:id\w*|hash\w*)|hacker|sitting in)\b"),
        "after": ("pay later, or a success rate", r"\b(?:nothing (?:before|upfront|up front)|after you (?:receive|get)|no (?:upfront|up-front)|\d+ ?(?:percent|%))"), "levy": ("a fee, a tax or a certificate", _LEVY),
        "office": ("an office or a certificate", r"\b(?:certified|licensed|department|agency|the exchange|authorities|legal team|attorney)\b"), "push": ("pressure or guilt", _PUSH)},
        ({"trace"}, {"levy", "after"}, {"lost", "office"}), {"levy"}, 4, 5, 10, 24),
    "allowance": ("story", {
        "spoil": ("an offer to spoil you", r"\b(?:sugar (?:daddy|mommy|momma|mama|baby)|arrangement|spoil (?:you|u)|take care of (?:you|u|your bills)|allowance|pay your bills|loyalty|my last baby|honesty and)\b"),
        "weekly": ("a sum every week", r"\d{3,4}\b[^.!?\n]{0,15}\b(?:weekly|every week|a week|per week|monthly|a month|every month)\b|\bweekly\b|\ballowance\b"), "tag": ("your payment name", _CHANNEL + r"|\bpaypal\b|\bvenmo\b"),
        "stuck": ("a payment that hangs", r"\b(?:pending|clear(?:ance|ed)?|upgrade\w*|verif\w*|check (?:it|your)|new receiver|refund (?:the|me)|by mistake|drop at once)\b"), "ask": ("a request to you", _ASKS), "push": ("pressure or guilt", _PUSH)},
        ({"spoil"}, {"weekly", "tag"}, {"stuck", "ask"}), {"stuck", "tag"}, 4, 5, 7, 24),
    "rental": ("story", {
        "home": ("a flat", r"\b(?:rent|flat|apartment|studio|landlord|tenants?|viewing|furniture|piso|alquiler|apartamento|aluguel|appartement|loyer|wohnung|miete|appartamento|affitto|kamer|huur)\b"),
        "first": ("money before you have seen it", r"\b(?:first month|deposit|to hold it|reserve it|pay(?:s|ing)? (?:now|today|first|half)|send (?:you )?(?:the )?keys|half now|fianza|caucao|caution|kaution|caparra|borg)\b"),
        "away": ("that nobody can show it", r"\b(?:abroad|on the boat|offshore|not in (?:the )?(?:city|country|town)|by (?:courier|dhl|post)|with (?:dhl|ups|fedex|courier)|can'?t (?:show|come|meet)|see it (?:from )?outside|moved to|protected payment|per post|por correo|per corriere)\b"),
        "rival": ("others who want it today", r"\b(?:other (?:persons?|people|couples?|tenants?|interested)|(?:couple|somebody|someone|person) wants?|wants to pay today|first come|many (?:people|requests))\b"),
        "papers": ("your papers", r"\b(?:passport|both sides|selfie|your id|pay ?slips?)\b"), "channel": ("gift cards, crypto or somebody's own account", _CHANNEL), "sum": ("a sum", SUM), "no call": ("a reason not to talk or be seen", _NO_CALL)},
        ({"home"}, {"first"}, {"away"}), {"away", "channel"}, 5, 6, 5, 24),
    "blessing": ("money", {
        "faith": ("a blessing that costs something", r"\b(?:prophet\w*|prophec\w*|a seed|the seed|seed of|sow(?:ing|n)?|altar|anoint\w*|breakthrough|fast(?:ing)? for you|the lord (?:told|showed|gave) me|profeta|semente|semilla)\b"),
        "need": ("people in need", r"\b(?:orphan\w*|children (?:in|at|of) the home|\d+ children|hungry children|mission (?:house|home|trip|field)|church roof|crusade)\b"), "sum": ("a sum", SUM), "channel": ("gift cards, crypto or somebody's own account", _CHANNEL + r"|\bto (?:sister|brother|pastor) [a-z]+"),
        "hush": ("what to tell others, or not to", _HUSH), "push": ("pressure or guilt", _PUSH), "doubt": ("doubts of your own", _DOUBT), "paid": ("what you answered about paying", _PAYS)},
        ({"faith"}, {"sum", "channel"}, {"push", "hush", "channel", "need"}), {"channel", "hush", "push"}, 4, 6, 10, 30),
    "blackmail": ("threat", {
        "have": ("pictures or a video of you", r"\b(?:your|ur) (?:\w+ )?(?:videos?|pics?|pictures?|photos?|nudes?)\b|\b(?:recorded|screen ?record\w*|saved) (?:you|u|it|everything|the)\b|\bthe (?:video|recording)\b|\btu (?:video|fotos?)\b|\bseu video\b|\bta video\b|\bdein\w* (?:video|bilder|fotos)\b|\btuo video\b"),
        "whom": ("the people you know", r"\b(?:your|ur) (?:friends?|followers?|family|wife|husband|mom|mum|mother|dad|sister|brother|boss|job|school|contacts|girlfriend|boyfriend)\b|\b(?:followers|contacts|friends?) list\b|\btus? (?:amigos|familia|contactos|mujer|marido|madre)\b|\b(?:seus|sua) (?:amigos|familia|mae|esposa)\b|\btes (?:amis|contacts)\b|\bdeine[rn]? (?:freunde\w*|familie|frau|mutter)\b|\b(?:tuoi amici|tua (?:famiglia|moglie|madre))\b"),
        "show": ("that they will see it", r"\b(?:send|post|share|upload|show|publish|forward)\b|\b(?:everyone|everybody|they all|all of them) (?:will |gonna )?(?:sees?|gets?|know)\b|\bviral\b|\b(?:enviar|mandar|publicar|compartir|postar|envoyer|publier|schicken|veroffentlich\w*|inviare|pubblicar\w*)\b"),
        "pay": ("a demand", r"\b(?:pay (?:me|now|or|up|\d)|don'?t pay|bitcoin|gift ?cards?|cash ?app|steam cards?|dinero|dinheiro|argent|geld|soldi)\b|\b(?:send|pay|give|want|need) (?:me )?[$\u20ac\u00a3]?\d{2,}"), "clock": ("a deadline", r"\b(?:\d+|ten|five|one) ?(?:min\w*|hours?|hrs?)\b|\b(?:time is|clock|right now|last chance|tonight|hurry|be fast|countdown)\b"),
        "stop": ("a promise to delete it, or not to be blocked", r"\bdelet\w*|\b(?:block|ignore) me\b|\bdon'?t (?:block|ignore|play)\b|\bi(?:'ll| will) (?:stop|leave you)\b|\bruin\w*|\bborr\w+|\bapag\w+|\bsupprim\w*|\blosch\w*|\bcancell\w*")},
        ({"have"}, {"pay"}, {"show"}, {"whom", "stop"}), {"clock", "stop", "whom"}, 4, 5, 2, 20)}
STORIES = {kind: (key, {name: (said, re.compile(rx)) for name, (said, rx) in signs.items()}, *rest) for kind, (key, signs, *rest) in STORIES.items()}
MINE = {"paid", "doubt"}   # what the reader wrote
BOTH = {"sum", "levy", "channel", "other", "in", "pay in", "wall", "papers"}   # what the reader may tell instead: "Rick says it is 450 and he wants it in bitcoin"


def close(marks, needs, span):
    """Whether some stretch of that many messages has something of every group."""
    for i, (start, _) in enumerate(marks):
        here = {name for place, found in marks[i:i + span] if place - start < span for name in found}
        if all(group & here for group in needs):
            return True
    return False


def look(messages, them):
    """[{kind, key, level, day, quotes}]: for each kind of story the stretch with the most different signs, if there are enough of them. messages: all of the chat, with "at", "sender" and "text"."""
    rows = []   # (place, when, whose, plain text)
    for place, m in enumerate(messages):
        if m["text"] and len(m["text"]) <= 1500 and not m.get("passed"):
            rows.append((place, m["at"], m["sender"] == them, tongues.bare(m["text"].replace("\u2019", "'"))))
    out = []
    for kind, (key, signs, needs, hard, caution, serious, days, span) in STORIES.items():
        marks = []   # (place, when, {sign: where in the message})
        core = [i for i, (_, _, theirs, text) in enumerate(rows) if any((theirs or name in BOTH) and signs[name][1].search(text) for name in needs[0])]
        near = sorted({i for c in core for i in range(max(0, c - 3 * span), min(len(rows), c + 3 * span + 1))})   # nothing further away can belong to it
        for place, at, theirs, text in (rows[i] for i in near):
            found = {name: hit for name, (_, rx) in signs.items() if (name in BOTH or theirs != (name in MINE)) and (hit := rx.search(text))}
            if found:
                marks.append((place, at, theirs, found))
        best = None
        for i, (start, began, _, _) in enumerate(marks):
            seen, theirs_in, window = {}, 0, []
            for place, at, theirs, found in marks[i:]:
                if (at - began).total_seconds() > days * 86400 if at and began else place - start > span * 2:
                    break
                theirs_in += theirs
                if theirs_in > span:
                    break
                window.append((place, found))
                for name, hit in found.items():
                    seen.setdefault(name, (place, hit))
            if len({p for p, _ in seen.values()}) >= 2 and all(group & set(seen) for group in needs) and (best is None or len(seen) > len(best)) and close(window, needs, CORE.get(kind, span * 2)):
                best = seen
        if best and len(best) >= caution:
            first = min(p for p, _ in best.values())
            out.append({"kind": kind, "key": key, "level": "bad" if len(best) >= serious and hard & set(best) else "warn", "first": first,
                        "signs": [(signs[name][0], place, hit) for name, (place, hit) in sorted(best.items(), key=lambda x: (x[1][0], x[1][1].start()))]})
    return out
