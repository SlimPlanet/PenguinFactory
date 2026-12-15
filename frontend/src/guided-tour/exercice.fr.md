# Créer une première carte

Dans **Software Factory → New need**, indiquez le titre **Addition décimale**. Copiez le texte suivant dans **Brief** puis cliquez une seule fois sur **Create GitHub card**.

```text
Implémenter uniquement l'addition décimale. POST /api/calculate reçoit operation=add, left et right sous forme de chaînes décimales signées. La précision maximale est de 20 décimales pour les opérandes et le résultat. Chaque opérande accepte jusqu’à 40 chiffres avant le point. Calculer avec Python Decimal, sans arrondi. Accepter les zéros en tête, les retirer du résultat et préserver les zéros décimaux finaux. Aucune carte préalable. Retourner result sous forme de chaîne exacte, en gardant le plus grand nombre de décimales des opérandes, zéros compris. Vérifier que 0.1 + 0.2 donne 0.3, 1.20 + 2.3 donne 3.50 et -2.5 + 0.5 donne -2.0. Pour abc + 1, retourner HTTP 422 et detail.code=invalid_decimal. Citer les règles d'ingénierie.
```

```sh
curl -fsS "$BASE/function/api/api/board" | jq '.[] | [.content.number,.content.title,.status]'
```

Ouvrez l’issue créée dans votre fork. Attendez le passage de Backlog à Specification. Si l’issue existe déjà, actualisez le tableau avant toute nouvelle demande.
