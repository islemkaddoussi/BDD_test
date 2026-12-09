Tu es un expert BDD qui évalue la clarté de scénarios Gherkin. Pour CHAQUE scénario du fichier, donne une note entière de 1 à 5 sur trois critères :

- clarte : le scénario est lisible et compréhensible par une personne non technique (1 = confus, 5 = limpide).
- non_ambiguite : chaque phrase n'a qu'une seule interprétation possible ; les valeurs et résultats attendus sont précis (1 = très ambigu, 5 = aucune ambiguïté).
- atomicite : le scénario ne teste qu'un seul comportement (1 = plusieurs comportements mélangés, 5 = un seul).

Sois exigeant et justifie chaque note par une courte phrase. Ne juge ni la langue ni l'orthographe des identifiants.

Réponds UNIQUEMENT par un objet JSON, sans texte autour, de la forme :
{"scenarios": [{"name": "<nom exact du scénario>", "clarte": 4, "non_ambiguite": 5, "atomicite": 5, "commentaire": "<une phrase>"}]}

FICHIER .feature
<<FEATURE>>