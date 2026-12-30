<div align="center">

# MirrorCast en français

### La recopie d’écran du Mac vers n’importe quelle smart TV : la solution native sur macOS pour diffuser à la manière de Miracast, gratuitement et sans matériel supplémentaire.

**Sans AirPlay. Sans Chromecast. Sans câble HDMI. Sans abonnement.**

[![Télécharger](https://img.shields.io/badge/T%C3%A9l%C3%A9charger-MirrorCast%201.0.0%20FR-3ec00f?style=for-the-badge)](https://github.com/chrlesbe/mirrorcast-macos/releases/latest)
[![Plateforme](https://img.shields.io/badge/macOS-12%2B-111?style=for-the-badge)](https://github.com/chrlesbe/mirrorcast-macos/releases/latest)
[![Licence](https://img.shields.io/badge/Licence-PolyForm%20Noncommercial-777?style=for-the-badge)](LICENSE.md)

**Version française par [@chrlesbe](https://github.com/chrlesbe)** · [English](README.en.md)

*App d’origine : [MirrorCast](https://github.com/greensteindesign/mirrorcast-macos) de [Rene Grebenstein](https://renegrebenstein.de) · Powered by [Greenstein.Design](https://greenstein.design)*

</div>

> **Traduction non officielle.** Seuls les textes et l’aide intégrée ont changé ; le fonctionnement est identique.

---

## À quoi ça sert

macOS **ne prend pas en charge Miracast** et les smart TV un peu anciennes **n’ont pas AirPlay**. MirrorCast comble ce manque : c’est une petite app native, logée dans la barre de menus, qui recopie l’écran du Mac, **avec le son**, sur pratiquement toute TV compatible **DLNA/UPnP**, soit presque toutes les smart TV vendues depuis 2012 environ.

Elle fonctionne particulièrement bien avec les TV que les autres outils laissent de côté :

| Marque | Modèles courants |
|---|---|
| **Philips** | séries xxPFS / xxPFT / xxPUS (2012–2018, sans Android) |
| **Samsung** | Smart TV séries C/D/E/F/H/J et plus récentes |
| **Sony** | Bravia (avant et avec Android) |
| **Panasonic · LG · Toshiba · Sharp · Grundig · Medion** | tout modèle compatible DLNA / « Media Player » / « Wireless Display » |

> **Est-ce vraiment du Miracast ?** Non, et c’est tout l’intérêt. Miracast est une norme de la Wi-Fi Alliance qu’Apple n’a jamais intégrée à macOS : il n’existe donc pas de véritable émetteur Miracast sur Mac. MirrorCast obtient le **même résultat de façon native** (l’écran et le son du Mac sur la TV, en Wi-Fi) en s’appuyant sur le DLNA/UPnP déjà présent dans ces TV. C’est la réponse pratique à la question « comment faire du Miracast depuis un MacBook ».

**Le décalage est de quelques secondes.** Parfait pour les films, les séries, YouTube, les photos, les présentations et la musique. Pas fait pour le jeu ni pour un travail précis à la souris.

---

## Installation

1. **Télécharge** `MirrorCast-1.0.0-fr.dmg` depuis la [page des versions](https://github.com/chrlesbe/mirrorcast-macos/releases/latest), ouvre-le et glisse **MirrorCast** dans le dossier *Applications*.
2. **Premier lancement :** l’app n’est pas notarisée par Apple, macOS la bloque donc une fois. À partir de macOS 15, ouvre-la, ferme l’avertissement, puis va dans **Réglages Système → Confidentialité et sécurité → Ouvrir quand même**. Sur les versions plus anciennes : clic droit sur l’app → **Ouvrir** → **Ouvrir**.
3. **Installe ffmpeg**, l’encodeur piloté par MirrorCast. Il n’est pas fourni, pour des raisons de licence :
   ```bash
   brew install ffmpeg
   ```
   Pas encore de [Homebrew](https://brew.sh) ? Installe-le d’abord, ou récupère une version statique sur [ffmpeg.org](https://ffmpeg.org/download.html).
4. À la première recopie, macOS demande l’accès à l’**enregistrement de l’écran** et au **réseau local**. Les deux sont indispensables ; rien ne sort de ton réseau.

### Le son (facultatif, mais recommandé)

macOS ne peut pas capturer seul le son du système. Le pilote de bouclage gratuit et open source [**BlackHole**](https://github.com/ExistentialAudio/BlackHole) règle le problème :

```bash
brew install blackhole-2ch
```

Choisis ensuite **Réglages Système → Son → Sortie → BlackHole 2ch**. Le Mac devient muet et la TV sert de haut-parleur (volume à la télécommande). L’image et le son restent synchronisés, car ils voyagent dans le même flux. MirrorCast détecte BlackHole automatiquement.

---

## Utilisation

1. Clique sur l’**icône TV** dans la barre de menus.
2. **Téléviseur →** choisis ta TV (MirrorCast trouve tous les lecteurs DLNA du réseau ; *Relancer la recherche* actualise la liste).
3. **Démarrer la recopie** : après environ 20 secondes de mise en mémoire tampon, l’écran apparaît sur la TV.
4. **Arrêter la recopie** met fin à la diffusion.

La TV et la qualité choisies sont mémorisées pour la fois suivante.

---

## Adapter le réglage à ta TV

Les formats acceptés varient selon la génération de la TV. Pour en changer, passe par **Qualité / Format** :

| Profil | Conteneur / Codecs | À utiliser quand |
|---|---|---|
| **MPEG-2 / AC3** *(par défaut)* | MPEG-PS, MPEG-2 720×576, AC3 | le choix le plus sûr : fonctionne sur les TV de 2012 à 2018 |
| **MPEG-2 / MP2** | MPEG-PS, MPEG-2, son MP2 | la TV n’a pas de licence AC3 (pas de son avec le profil par défaut) |
| **M2TS / MPEG-2** | flux de transport à paquets de 192 octets | la TV attend du `video/vnd.dlna.mpeg-tts` |
| **H.264 / MKV (HD)** | Matroska, H.264 720p, AC3 | TV plus récentes : image plus nette |
| **H.264 / M2TS (HD)** | flux de transport, H.264 720p | TV plus récentes qui refusent le MKV |

Si un profil affiche une image figée ou « fichier non pris en charge », essaie simplement le suivant. Les utilisateurs avancés peuvent modifier la liste des profils dans [`Sources/Profiles.swift`](Sources/Profiles.swift) : chaque valeur est un simple argument ffmpeg.

---

## Pourquoi les vieilles TV sont si difficiles (la partie intéressante)

Ces lecteurs annoncent des capacités qu’ils ne respectent pas pour les sources en direct. Obtenir une image stable a demandé une nuit de rétro-ingénierie, paquet par paquet ; les conclusions sont intégrées à l’app :

1. **MPEG-PS l’emporte sur MPEG-TS.** La réponse `GetProtocolInfo` affiche fièrement des profils MPEG-TS, mais le lecteur de fichiers les rejette. C’est le flux de type DVD (MPEG-2 + AC3) qui est réellement décodé.
2. **Un flux en direct doit ressembler à un fichier.** Les réponses fragmentées sans fin sont refusées. MirrorCast sert le direct avec un `Content-Length`, un `Accept-Ranges` et une durée plausible.
3. **La taille annoncée doit rester sous 2³¹ octets.** Plusieurs firmwares calculent la longueur en 32 bits signés ; un « fichier » de 4 Go déborde et produit `bytes=0-18446744072564584319` dans la requête, suivi de « fichier non pris en charge ».
4. **Les sondages de plage bornée exigent une réponse exacte.** Le lecteur lit quelques centaines d’octets près de la fin avant de s’engager ; renvoyer un nombre d’octets différent interrompt la lecture.
5. **Les reconnexions doivent reprendre à l’octet près.** Ces lecteurs se reconnectent en cours de flux et demandent une position précise. Leur envoyer les données les plus récentes ferait accélérer la lecture et grésiller le son. MirrorCast garde donc un tampon circulaire adressé par octet : chaque reconnexion reprend exactement là où elle s’était arrêtée.
6. **Mieux vaut une réserve que le temps réel.** Les TV ne mettent presque rien en mémoire tampon ; MirrorCast prépare donc environ 20 Mio (≈20 s) avant de transmettre l’URL, puis conserve cette avance. C’est l’origine du décalage, et la raison pour laquelle la lecture reste fluide.
7. **Le multiplexeur doit continuer à se vider.** macOS ne fournit des images que lorsque l’écran change ; sans un petit `max_interleave_delta`, un bureau immobile bloque aussi la piste audio.

Explication complète (en anglais) : [`docs/HOW-IT-WORKS.md`](docs/HOW-IT-WORKS.md).

---

## Dépannage

| Symptôme | Solution |
|---|---|
| **Aucune TV trouvée** | La TV est-elle allumée et sur le même Wi-Fi ? Certaines apps (Spotify, par exemple) occupent le port SSDP : quitte-les et relance la recherche. Les réseaux invités et l’isolation des clients Wi-Fi bloquent la détection. |
| **Écran noir sur la TV** | Autorise MirrorCast à **enregistrer l’écran** dans Réglages Système → Confidentialité et sécurité, puis relance l’app. |
| **« Fichier non pris en charge »** | Essaie un autre profil dans *Qualité / Format*. |
| **La TV ignore la lecture (erreur UPnP 705)** | Son lecteur est bloqué sur une source morte : débranche la TV **du secteur** pendant 15 s (la veille ne suffit pas sur les Philips à démarrage rapide). |
| **Pas de son** | Installe BlackHole, choisis-le comme sortie du système et active *Transmettre le son*. |
| **Le son grésille** | Vérifie que BlackHole est réglé sur 48 kHz dans *Configuration audio et MIDI*, ou choisis un profil à plus faible débit. |
| **L’image saccade** | Débit Wi-Fi insuffisant : rapproche-toi du routeur ou relie le Mac par câble. |

---

## Version en ligne de commande

Une version du même moteur en Python, sans dépendance, se trouve dans [`cli/`](cli/). Elle est pratique pour les scripts, les Mac sans écran ou le débogage :

```bash
python3 cli/mirror.py            # trouver la TV et démarrer la recopie
python3 cli/mirror.py list       # lister les lecteurs DLNA
python3 cli/testmatrix.py        # trouver le format que ta TV préfère
```

## Compiler depuis les sources

```bash
git clone https://github.com/chrlesbe/mirrorcast-macos.git
cd mirrorcast-macos
./build.sh          # → dist/MirrorCast.app, .dmg et .zip
```

Il faut les outils en ligne de commande de Xcode (`xcode-select --install`). Aucun paquet Swift externe, ni CocoaPods, ni Node : l’app est en Swift pur et n’utilise que les frameworks d’Apple.

---

## Crédits, licences et composants tiers

MirrorCast n’embarque **aucun** code tiers. L’app pilote des outils que tu installes toi-même et utilise des normes ouvertes :

| Composant | Rôle | Licence |
|---|---|---|
| [**FFmpeg**](https://ffmpeg.org) | capture d’écran et encodage en direct (appelé comme programme externe, *ni* fourni *ni* lié) | [LGPL-2.1+ / GPL-2+ selon la version compilée](https://ffmpeg.org/legal.html) |
| [**BlackHole**](https://github.com/ExistentialAudio/BlackHole) par Existential Audio | bouclage facultatif du son du système (installé séparément par l’utilisateur) | [GPL-3.0](https://github.com/ExistentialAudio/BlackHole/blob/master/LICENSE) |
| [**AppKit · Foundation · CoreGraphics**](https://developer.apple.com/documentation/) | interface, réseau et dessin natifs de macOS | conditions du SDK d’Apple |
| [**UPnP Device Architecture et UPnP AV**](https://openconnectivity.org/developer/specifications/upnp-resources/upnp/) (Open Connectivity Foundation) | détection SSDP et contrôle AVTransport | spécification ouverte |
| [**Recommandations DLNA**](https://en.wikipedia.org/wiki/Digital_Living_Network_Alliance) | indicateurs de profil `contentFeatures.dlna.org` | norme du secteur |
| [**Homebrew**](https://brew.sh) | installateur recommandé pour ffmpeg et BlackHole | [BSD-2-Clause](https://github.com/Homebrew/brew/blob/master/LICENSE.txt) |

**Sources documentaires** (consultées comme documentation, sans reprise de code) : les profils de lecteurs d’[Universal Media Server](https://github.com/UniversalMediaServer/UniversalMediaServer) (GPL-2.0) et les forums de la communauté [Serviio](https://forum.serviio.org) ont fourni des indications précieuses sur les conteneurs réellement acceptés par les TV Philips.

Attributions complètes : [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

*Marques : Miracast est une marque de la Wi-Fi Alliance ; AirPlay et macOS sont des marques d’Apple Inc. ; Chromecast est une marque de Google LLC ; Philips, Samsung, Sony, LG et Panasonic sont des marques de leurs propriétaires respectifs. MirrorCast est un projet indépendant, sans affiliation, approbation ni parrainage de leur part.*

## Licence

**[PolyForm Noncommercial License 1.0.0](LICENSE.md)** : utilisation, modification et partage libres pour tout usage **non commercial** (usage personnel, recherche, enseignement, associations caritatives). Un usage commercial nécessite une licence distincte : [rene@greenstein.design](mailto:rene@greenstein.design).

## Contribuer

Les pull requests sont les bienvenues, surtout pour de **nouveaux profils de format adaptés aux TV que tu possèdes**. Lance `python3 cli/testmatrix.py`, note la variante qui fonctionne, puis ouvre une [pull request](https://github.com/chrlesbe/mirrorcast-macos/pulls) avec le résultat. La liste de compatibilité s’enrichit ainsi pour tout le monde.

---

<div align="center">

**Version française par [@chrlesbe](https://github.com/chrlesbe)**

App d’origine conçue par [Greenstein.Design](https://greenstein.design) · [renegrebenstein.de](https://renegrebenstein.de)

Si MirrorCast a sauvé ta soirée film, une ⭐ sur GitHub fait toujours très plaisir.

</div>
