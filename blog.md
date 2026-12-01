# SintBench

In mijn stress om dit jaar weer in hoog tempo een aantal gedichten voor mijn schoonfamilie te schrijven, merkte ik iets interessants op. De beste taalmodellen zijn nog steeds (zeer) slecht in het schrijven van gedichten. Waar een coding agent in hoog tempo een volledige applicatie nabouwt, en de AI-frontier post-quantum encryptie kraakt en nieuwe medicijnen ontdekt, hebben OpenAI, Anthropic en Google nog steeds de grootste moeite om mij te ondersteunen in mijn pogingen een gedicht voor mijn schoonmoeder te schrijven.

Dit leidde tot een idee: **SintBench**. Een benchmark waarin we verschillende modellen, zowel open als closed source, vergelijken in hun vermogen om een Sinterklaasgedicht te schrijven. Zonder al te veel te overdrijven, vermoed ik dat dit de laatste stap naar AGI is. Maar hoe meet je hoe goed een Sinterklaasgedicht is? En gaat onze afhankelijkheid van de Amerikanen zo ver dat we mogelijk volgend jaar weer onze eigen gedichten met de hand moeten schrijven?

## Benchmarken van gedichten

Benchmarking is een techniek die je in veel vakgebieden tegenkomt. Denk bijvoorbeeld aan het runnen van zware software met een computer, of .. In de praktijk geef je een moeilijke taak aan een systeem, en kijk je vervolgens hoe goed het systeem presteert. Wij leggen elk taalmodel dat we doormeten een aantal taken voor. Hierin variëren we de lengte en stijl van een sinterklaasgedicht, en geven we wat extra details mee om aan te houden. Een taak ziet er als volgt uit:

> **[Element]** insert taak

### De taken

In totaal zijn het 50 taken. Elke taak gaat over een verzonnen persoon, waarbij we ook een aantal details meegeven. Denk bijvoorbeeld aan een vader die de vaatwasser vaker moet inruimen. Daarbij hoort een cadeau, een rijmschema en een lengte. Soms mag het cadeau niet genoemd worden, want dat is natuurlijk de helft van de lol. Daarnaast geven we aan hoe scherp het gedicht mag zijn, van een zachtaardig gedicht (je lieve schoonmoeder) tot een roast van die ene collega. Voor de liefhebber zitten er ook een paar extra lastige opdrachten tussen, zoals een acrostichon waarbij de eerste letters van de regels samen BARTHOLOMEUS moeten vormen. Succes.

### Hoe meet je een gedicht?

Vervolgens meten we hoe goed het model de taak heeft uitgevoerd. Dit doen we in ons geval door een aantal eigenschappen van de output na te meten, en door een groep modellen te laten oordelen over de kwaliteit van de output met betrekking tot een paar eigenschappen.

> **[Element]** beschrijving van eigenschappen

**Vorm.** Het nameten gaat over de vorm. Rijmt het gedicht volgens het schema dat we vroegen? Dat klinkt simpel, maar Nederlands rijm is lastiger dan je denkt. "Hond" rijmt op "bont", ook al schrijf je ze anders. En "weet je" rijmt prima op "Margreetje", terwijl dat twee woorden tegen één zijn. Daarom kijken we niet naar de spelling, maar naar de klank: we zetten het einde van elke regel om naar klanken en vergelijken die vanaf de laatste klinker met klemtoon. Een woord op zichzelf rijmen telt niet. Dat lijkt me vanzelfsprekend, maar een van de modellen in onze eerste test rijmde vrolijk "morgen" op "morgen" en "plant" op "plant". Ook kijken we of regels die op elkaar rijmen ongeveer even lang zijn. Een korte regel die rijmt op een regel van drie keer zo lang leest als een struikelpartij.

**De jury.** Het oordelen laten we over aan een jury van vijf modellen, elk van een andere aanbieder. Die geven elk gedicht een cijfer van 1 tot 5 op zes punten: creativiteit, verhaallijn, humor, durf, hoe persoonlijk het is, en of het als natuurlijk Nederlands leest of dat de zinnen zijn verbogen om maar een rijm te halen. Bij durf kijken we niet of een gedicht zo gemeen mogelijk is, maar of het precies zo hard plaagt als gevraagd. Een gedicht voor een kind van vijf dat de vloer aanveegt met het kind scoort dus laag. De jury weet niet welk model het gedicht schreef, en een model beoordeelt nooit gedichten van zijn eigen familie. Claude mag dus niet stiekem Claude een tien geven.

**Het eindcijfer.** Alles samen geeft een eindcijfer van 0 tot 100: 30% voor het rijm, 10% voor de lengte van de regels en 60% voor de jury.

### Het wiel

We hebben het wiel overigens niet helemaal zelf uitgevonden. Eerder dit jaar verscheen POEMetric, een onderzoek dat 30 taalmodellen langs dezelfde soort meetlat legde, maar dan voor Engelse poëzie. Hun conclusie: modellen zijn goed in de vorm, maar als het om creativiteit en eigenheid gaat, blijven ze ver achter bij mensen. Wij waren benieuwd of dat voor Sinterklaasgedichten ook geldt.

> **[Link]** hier ergens ook nog de link naar het onderzoek op benchmarken van poems

## Resultaten

Tijd voor de uitslag. Hieronder zie je de totaalscore van alle modellen. Om de modellen een spiegel voor te houden, hebben we er ook een menselijke referentie tussen gezet: echte Sinterklaasgedichten van het internet. We hebben alleen gedichten meegenomen die aantoonbaar van voor december 2022 zijn, toen ChatGPT uitkwam. Zo weten we zeker dat ze door een mens geschreven zijn, met alle hulp van een rijmwoordenboek die daarbij hoort.

> **[Element]** interactieve elementen die eerst de algemene score showt van alle modellen, en ook de 'human reference'

**{X}** wint, met een score van **{X}**.

> **[Invullen]** één of twee zinnen over de verrassing van de uitslag: verslaan de open modellen de frontiermodellen, of juist helemaal niet?

### Per onderdeel

Een totaalscore zegt natuurlijk niet alles. Het ene model rijmt foutloos maar is zo saai als een pepernoot van vorig jaar, het andere is hilarisch maar vergeet halverwege voor wie het gedicht ook alweer was. Hieronder kun je per onderdeel zien waar elk model goed in is.

> **[Element]** OOK vergelijken welke modellen op welke assen goed scoren

> **[Invullen]** opvallende dingen per as, bijvoorbeeld: wie durft echt te roasten, wie schrijft het meest natuurlijke Nederlands, en wie begint elk gedicht met "Sinterklaas zat te denken"?

### Lees zelf

Geloof je de jury niet? Terecht, het zijn ook maar modellen. Daarom kun je hieronder zelf door de gedichten bladeren en je eigen oordeel vellen.

> **[Element]** iets waarmee je ook de daadwerkelijke gedichten kan inspecteren

## Wie is de beste schrijver van Gradient?

Een benchmark voor gedichten zonder dat wij er zelf aan meedoen zou natuurlijk laf zijn. Daarom hebben we onze eigen gedichten van de afgelopen jaren door precies dezelfde molen gehaald. Hetzelfde rijm, dezelfde lengtecheck en dezelfde jury, die niet weet dat het om mensen gaat.

> **[Element]** kleine sectie over hoe goed onze gedichten zijn versus de AI

> **[Invullen]** verslaan we de modellen? En wie van ons is de beste dichter? Hier is ruimte om een collega publiekelijk te vernederen.

## soev-sint-1

> **[Let op]** BIG IF: alleen als het finetunen lukt. Anders gaat deze sectie eruit.

Als je dan toch een benchmark hebt, kun je ook proberen hem te winnen. Daarom hebben we **{model}**, het beste open model dat nog klein genoeg is om goedkoop te draaien (onder de 35 miljard parameters), bijgeschoold op goede Sinterklaasgedichten. Het resultaat: **soev-sint-1**.

> **[Invullen]** hoe scoort soev-sint-1 ten opzichte van de grote modellen?

Voor een fractie van de kosten haalt het **{X}**. Daarmee is het misschien niet het slimste model ter wereld, maar wel de beste Sinterklaasdichter die je op je eigen laptop kunt draaien. Wat mij betreft de belangrijkste modelrelease van het jaar.

## Open source

SintBench is volledig open source. De rijmchecker, de 50 taken, de jury en alle scores staan op GitHub. Mis je een model, of heb je een taak die nog lastiger is dan BARTHOLOMEUS? Voeg hem toe, we zijn benieuwd.

En dan nog die afhankelijkheid van de Amerikanen. Alle modellen in deze benchmark draaiden via ons eigen platform, en een groot deel daarvan zijn open modellen op Europese servers. Daarmee wil ik niet zeggen dat soevereine AI vooral bestaat om Sinterklaasgedichten te schrijven. Maar het is een begin.

---

> *Sint vroeg aan Claude, aan Gemini en aan GPT:*\
> *schrijf voor mijn schoonmoeder een gedicht, met een goed idee.*\
> *Ze rijmden morgen op morgen en plant op plant,*\
> *dus nam de Sint toch maar zelf de pen in de hand.*

<sub>Rijm 100%, lengtebalans 100%. Ja, ik heb het nagemeten.</sub>
