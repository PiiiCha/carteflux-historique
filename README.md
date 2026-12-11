# Collecte CarteFlux 24 h/24 (GitHub Actions)

Ce dépôt relève CarteFlux (RTE) toutes les heures, même quand les PC d'Enerdigit sont éteints, et garde l'historique dans `historique/` :
- `sites_AAAA-MM.csv.gz` : horodate ; site ; prod_MW ; conso_MW (un fichier compressé par mois, environ 8 Mo) ;
- `production_AAAA-MM.csv.gz` : bilan de production par région et filière ;
- `segments_AAAA-MM.csv.gz` : niveau de flux (1 à 5) des lignes 225/400 kV, et `segments_geometrie.geojson` : leur tracé symbolique ;
- `sites_coordonnees.csv` et `collecte.log`.

## Mise en place (10 minutes)
1. Sur github.com : **New repository**, nom `carteflux-historique`, **Private**, sans README.
2. **Add file › Upload files** : déposer `collecte_carteflux.py`, `README.md` et les dossiers `historique` (les 20 relevés déjà collectés) et `.github`.
   Le dossier `.github` est caché sous Windows : dans l'Explorateur, Affichage › Afficher › Éléments masqués.
   Si l'envoi du dossier `.github` ne passe pas, créer le fichier à la main : **Add file › Create new file**, nom
   `.github/workflows/collecte.yml`, et y coller le contenu du fichier fourni.
3. Onglet **Actions** : autoriser les workflows si GitHub le demande, ouvrir « Collecte CarteFlux », **Run workflow**.
   Après 1 minute, un fichier `historique/sites_AAAA-MM.csv.gz` doit apparaître dans le dépôt.
4. Récupération sur le PC : cloner le dépôt (GitHub Desktop ou `git clone`) dans
   `XX_QGis/Python/CarteFlux/github`. `mise_a_jour.py` fait ensuite `git pull` à chaque passage et fusionne cet
   historique avec celui du PC.

## Bon à savoir
- Coût : chaque passage compte 1 minute d'Actions, soit environ 1 500 minutes par mois. Un compte gratuit en offre
  2 000 par mois pour les dépôts privés. En cas de dépassement, supprimer la ligne `cron: "37 * * * *"`.
- GitHub peut retarder un passage de quelques minutes aux heures chargées. Le second passage horaire rattrape
  l'heure, mais quelques trous restent possibles ; `collecte.log` les montre.
- Si RTE refuse les appels depuis les serveurs de GitHub, `collecte.log` affiche une ERREUR : garder alors la
  collecte du PC ou passer par une petite machine virtuelle.
