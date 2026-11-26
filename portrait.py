# TP : le portrait des communes du Parc dans un fichier PMTiles
# À lancer dans le terminal, depuis le dossier du TP : python3 portrait.py

import subprocess
from pathlib import Path

import geopandas as gpd

SEUIL = 1 # en % de la surface de la commune

# Un lancement repart de zéro : les deux fichiers d'un lancement précédent sont d'abord supprimés
for sortie in ("donnees/portrait.gpkg", "donnees/portrait.pmtiles"):
    Path(sortie).unlink(missing_ok=True) # missing_ok : pas d'erreur au premier lancement

# 1. Les données du zip
communes = gpd.read_file("donnees/communes_64_65.gpkg", layer="communes") # tracé généralisé
precis = gpd.read_file("donnees/communes_64_65.gpkg", layer="communes_precis") # tracé à pleine précision
coeur = gpd.read_file("donnees/pnp_coeur.geojson")
aire = gpd.read_file("donnees/pnp_aire_adhesion.geojson")
print("CRS :", communes.crs, precis.crs, coeur.crs, aire.crs)
coeur = coeur.to_crs(2154) # Lambert-93, en mètres
aire = aire.to_crs(2154)

# 2. Part de chaque commune en cœur et en aire d'adhésion, en %
precis["part_coeur"] = 100 * precis.intersection(coeur.union_all()).area / precis.area
precis["part_aire"] = 100 * precis.intersection(aire.union_all()).area / precis.area
precis["part_parc"] = precis["part_coeur"] + precis["part_aire"]

touchent = precis[precis["part_parc"] > 0].sort_values("part_parc")
print("communes qui touchent le Parc :", len(touchent))
print(touchent[["nom", "part_parc"]].iloc[35:42].to_string(index=False))

# 3. Communes retenues : au moins SEUIL % de leur surface dans le Parc
precis.loc[precis["part_coeur"] < SEUIL, "part_coeur"] = 0
precis.loc[precis["part_aire"] < SEUIL, "part_aire"] = 0
retenues = precis[precis["part_parc"] >= SEUIL][["code_insee", "part_coeur", "part_aire"]]

portrait = communes.merge(retenues, on="code_insee")
portrait["coeur_km2"] = (portrait["surface_km2"] * portrait["part_coeur"] / 100).round(1)
portrait["part_coeur"] = portrait["part_coeur"].round(1)
portrait["part_aire"] = portrait["part_aire"].round(1)
portrait["statut"] = "aire d'adhésion seulement"
portrait.loc[(portrait["part_coeur"] > 0) & (portrait["part_aire"] > 0), "statut"] = "cœur et aire d'adhésion"
portrait.loc[(portrait["part_coeur"] > 0) & (portrait["part_aire"] == 0), "statut"] = "cœur, hors aire d'adhésion"
portrait["rayon"] = (0.25 * portrait["population"] ** 0.5).round(1) # rayon du cercle, en pixels

# 4. Un point par commune, dans la commune
symboles = portrait.copy()
symboles["geometry"] = portrait.representative_point()

print("communes retenues :", len(portrait))
print(portrait["statut"].value_counts().to_string())
print("habitants :", portrait["population"].sum(), "; de", portrait["population"].min(), "à", portrait["population"].max())
print("points dans leur commune :", symboles.within(portrait).sum(), "/", len(portrait))
print("parts en cœur (%) :", sorted(portrait.loc[portrait["part_coeur"] > 0, "part_coeur"]))

# 5. Un GeoPackage qui réunit les trois couches
portrait.to_crs(4326).to_file("donnees/portrait.gpkg", layer="communes")
symboles.to_crs(4326).to_file("donnees/portrait.gpkg", layer="symboles")
coeur.to_crs(4326).to_file("donnees/portrait.gpkg", layer="coeur")

# 6. Le GeoPackage converti en PMTiles par ogr2ogr, l'outil de conversion de GDAL
subprocess.run([
    "ogr2ogr", "-f", "PMTiles", # format de sortie
    "donnees/portrait.pmtiles", "donnees/portrait.gpkg", # sortie, puis entrée
    "-dsco", "MINZOOM=6", "-dsco", "MAXZOOM=14", # les niveaux de zoom de la pyramide
    "-preserve_fid",
], check=True) # check=True : une erreur d'ogr2ogr arrête le script

# 7. Ce que le tuilage a gardé, zoom par zoom
print("zoom   communes")
for zoom in range(6, 15):
    symboles_z = gpd.read_file("donnees/portrait.pmtiles", layer="symboles", ZOOM_LEVEL=zoom)
    print(f"{zoom:4}   {symboles_z['code_insee'].nunique():3} / {len(portrait)}")
