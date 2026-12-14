# Pulse

Pulse est un monitoring d'uptime découpé en services : on enregistre des cibles (sites, API, serveurs) et
Pulse vérifie qu'elles répondent. C'est aussi un projet d'apprentissage de Kubernetes : chaque étape ajoute
un service au produit et une notion Kubernetes au cluster.

Le cluster tourne en local avec [k3d](https://k3d.io) (k3s dans Docker). La cible finale est k3s sur un vrai
serveur, déployé en GitOps. La feuille de route complète est dans [ROADMAP.md](ROADMAP.md).

## État actuel

| Élément | État |
|---|---|
| Cluster k3d `pulse` (1 serveur + 2 agents) | fait |
| `pulse-api` : FastAPI + Redis, image multi-stage `pulse-api:0.1.0` | fait |
| Namespace `pulse` | fait |
| Redis : Deployment + Service ClusterIP | fait |
| `pulse-api` : ConfigMap, Deployment, Service | à venir |
| Ingress Traefik sur `pulse.localhost:8080` | à venir |

## Architecture (modèle C4)

Le [modèle C4](https://c4model.com) décrit un système en zoomant par niveaux : le contexte, puis les
conteneurs (au sens « unité déployable », pas forcément Docker), puis les composants. Les diagrammes
dynamiques montrent l'ordre des échanges pour un scénario donné.

Les diagrammes reprennent les conventions visuelles du C4 (couleurs, type entre crochets), mais sont écrits
en `flowchart` et `sequenceDiagram` Mermaid : contrairement au type `C4Context`, ils suivent le thème clair
ou sombre de GitHub.

### Niveau 1 : contexte

Qui utilise Pulse, et avec quoi Pulse communique.

```mermaid
flowchart TB
  dev["<b>Développeur</b><br/>[Person]<br/>Déclare l'état voulu avec kubectl,<br/>gère les cibles avec curl"]
  pulse["<b>Pulse</b><br/>[Software System]<br/>Enregistre des cibles et<br/>vérifie qu'elles répondent"]
  targets["<b>Cibles surveillées</b><br/>[External System]<br/>Sites et services HTTP, TCP, DNS"]
  notif["<b>Canaux d'alerte</b><br/>[External System]<br/>Webhook, Discord, email (étape 5)"]

  dev -->|"Gère les cibles<br/>[HTTP]"| pulse
  pulse -->|"Sonde à intervalle régulier<br/>[HTTP, TCP, DNS]"| targets
  pulse -->|"Alerte quand une cible tombe<br/>[HTTPS]"| notif

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#666,stroke:#444,color:#fff
  class dev person
  class pulse system
  class targets,notif external
```

### Niveau 2 : conteneurs dans le cluster k3d

Ce qui tourne réellement sur la machine, et par où passe une requête.

```mermaid
flowchart TB
  dev["<b>Développeur</b><br/>[Person]<br/>curl et kubectl"]

  subgraph host["Machine hôte [Docker]"]
    lb["<b>k3d-pulse-serverlb</b><br/>[Container: nginx]<br/>Hôte 8080 vers le port 80 des nœuds,<br/>port aléatoire vers l'API server 6443"]
    subgraph cluster["Cluster k3d pulse [k3s v1.35]"]
      subgraph kubesystem["Namespace kube-system"]
        traefik["<b>Traefik</b><br/>[Container: Ingress controller]<br/>Choisit le Service selon<br/>l'en-tête HTTP Host"]
        coredns["<b>CoreDNS</b><br/>[Container: DNS du cluster]<br/>Résout un nom de Service<br/>en ClusterIP"]
      end
      subgraph nspulse["Namespace pulse"]
        api["<b>pulse-api</b><br/>[Container: Python 3.14, FastAPI]<br/>Deployment à N réplicas, port 8000"]
        redis[("<b>redis</b><br/>[Container: Redis 8]<br/>1 réplica, Service ClusterIP 6379")]
      end
    end
  end

  dev -->|"curl pulse.localhost:8080<br/>[HTTP]"| lb
  lb -->|"Transmet<br/>[TCP 80]"| traefik
  traefik -->|"Service pulse-api:80<br/>[HTTP]"| api
  api -->|"Résout redis<br/>[DNS, UDP 53]"| coredns
  api -->|"redis://redis:6379<br/>[RESP sur TCP]"| redis

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#666,stroke:#444,color:#fff
  class dev person
  class lb,traefik,coredns,api,redis container
```

### Niveau 3 : les composants de Kubernetes

Ce qu'il y a dans chaque nœud. Avec k3s, tout le control plane tient dans un seul processus, mais les rôles
restent les mêmes que dans un Kubernetes classique.

```mermaid
flowchart TB
  dev["<b>Développeur</b><br/>[Person]<br/>kubectl"]

  subgraph cp["Control plane : k3d-pulse-server-0"]
    apiserver["<b>kube-apiserver</b><br/>[Component: API REST, TLS 6443]<br/>Seul point d'entrée : authentifie,<br/>valide et stocke les objets"]
    store[("<b>Datastore</b><br/>[Component: SQLite via kine, ou etcd]<br/>L'état voulu de tous les objets")]
    sched["<b>kube-scheduler</b><br/>[Component]<br/>Choisit un nœud pour chaque<br/>pod qui n'en a pas"]
    cm["<b>kube-controller-manager</b><br/>[Component: boucles de réconciliation]<br/>Contrôleurs Deployment,<br/>ReplicaSet, EndpointSlice..."]
  end

  subgraph node["Chaque nœud : server-0, agent-0, agent-1"]
    kubelet["<b>kubelet</b><br/>[Component: agent du nœud]<br/>Fait tourner les pods<br/>assignés à son nœud"]
    cri["<b>containerd</b><br/>[Component: runtime CRI]<br/>Stocke les images,<br/>crée les conteneurs"]
    proxy["<b>kube-proxy</b><br/>[Component: iptables]<br/>Traduit une ClusterIP<br/>en IP de pod (DNAT)"]
    cni["<b>Flannel</b><br/>[Component: CNI, VXLAN]<br/>Réseau des pods 10.42.0.0/16"]
  end

  dev -->|"kubectl apply, get, delete<br/>[HTTPS]"| apiserver
  apiserver -->|"Lit et écrit"| store
  cm -->|"Observe, crée les objets manquants<br/>[watch]"| apiserver
  sched -->|"Assigne un nœud<br/>[watch]"| apiserver
  kubelet -->|"Reçoit ses pods, publie leur statut<br/>[watch]"| apiserver
  proxy -->|"Suit Services et EndpointSlices<br/>[watch]"| apiserver
  kubelet -->|"Lance les conteneurs<br/>[gRPC CRI]"| cri

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef component fill:#85bbf0,stroke:#5d82a8,color:#000
  classDef external fill:#666,stroke:#444,color:#fff
  class dev person
  class apiserver,store,sched,cm,kubelet,cri,proxy,cni component
```

Aucun composant n'en appelle un autre directement : **tous passent par l'API server**. Chacun observe les
objets qui le concernent (un `watch`, une connexion HTTP longue durée qui pousse les changements) et agit.

### Dynamique : ce que déclenche `kubectl apply -f k8s/redis.yaml`

On déclare 2 objets (Deployment et Service), et les contrôleurs en créent 3 autres.

```mermaid
sequenceDiagram
  autonumber
  actor Dev as Développeur
  participant API as kube-apiserver
  participant DC as Contrôleur Deployment
  participant RSC as Contrôleur ReplicaSet
  participant SCH as kube-scheduler
  participant KL as kubelet de agent-0
  participant ESC as Contrôleur EndpointSlice

  Dev->>API: kubectl apply : Deployment redis et Service redis
  DC->>API: Voit un Deployment sans ReplicaSet, crée redis-658f76677f
  RSC->>API: Voit 0 pod sur 1 voulu, crée redis-658f76677f-8zzmt
  SCH->>API: Voit un pod sans nœud, l'assigne à agent-0
  KL->>API: Lance le conteneur, publie Running et l'IP 10.42.2.3
  ESC->>API: Pod prêt et labels compatibles, ajoute 10.42.2.3 à l'EndpointSlice
```

C'est la **boucle de réconciliation** : chaque contrôleur compare l'état voulu à l'état réel et agit pour
combler l'écart. Si on supprime le pod, le contrôleur ReplicaSet voit de nouveau « 0 sur 1 » et en recrée un.
C'est le même principe qu'un thermostat : on règle une consigne, et il corrige tout seul les écarts.

### Dynamique : le chemin d'une requête HTTP

```mermaid
sequenceDiagram
  autonumber
  actor Curl as curl sur l'hôte
  participant LB as k3d-pulse-serverlb
  participant SVCLB as svclb-traefik
  participant TR as Traefik
  participant API as Pod pulse-api
  participant DNS as CoreDNS
  participant R as Pod redis

  Curl->>LB: TCP 127.0.0.1:8080, NAT Docker vers le port 80 du LB
  LB->>SVCLB: Port 80 d'un nœud
  SVCLB->>TR: Redirige vers le Service Traefik
  TR->>API: Host pulse.localhost, règle d'Ingress vers le Service pulse-api
  API->>DNS: Qui est redis ?
  DNS-->>API: 10.43.7.76 (ClusterIP)
  API->>R: Connexion à 10.43.7.76:6379, réécrite par kube-proxy (DNAT) vers 10.42.2.3:6379
  R-->>API: Valeur du compteur
  API-->>Curl: JSON avec le nom du pod et le compteur
```

## Le réseau du cluster

Trois plages d'adresses coexistent, et chacune a un rôle précis.

| Plage | Quoi | Qui l'attribue | Stable ? |
|---|---|---|---|
| `10.200.6.0/24` (varie) | Les nœuds (conteneurs k3d) | Le réseau bridge Docker créé par k3d | tant que le cluster existe |
| `10.42.0.0/16` | Les pods, avec un `/24` par nœud (`10.42.0.x` server-0, `.1.x` agent-1, `.2.x` agent-0) | Flannel (CNI) | non : un pod recréé change d'IP |
| `10.43.0.0/16` | Les Services (ClusterIP) | L'API server | oui : c'est leur raison d'être |

- **Pod vers pod** : n'importe quel pod joint n'importe quel autre par son IP, sans NAT. Entre deux nœuds,
  Flannel encapsule la trame Ethernet (couche 2) dans un paquet UDP (VXLAN, couche 4) envoyé sur le réseau des nœuds.
- **Pod vers Service** : le nom `redis` est résolu par CoreDNS (le nom complet est `redis.pulse.svc.cluster.local`).
  La ClusterIP n'est portée par aucune interface : ce sont les règles iptables de kube-proxy qui réécrivent la
  destination (DNAT, couche 3) vers l'IP d'un pod présent dans l'EndpointSlice du Service.
- **Extérieur vers cluster** : port 8080 de l'hôte, load balancer k3d, port 80 d'un nœud, Traefik, puis
  routage selon l'en-tête HTTP `Host` (couche 7).

## Démarrage rapide

Prérequis : Docker, [k3d](https://k3d.io) et [kubectl](https://kubernetes.io/docs/tasks/tools/), plus
[uv](https://docs.astral.sh/uv/) pour développer l'API.

```sh
# 1. Cluster : 1 serveur, 2 agents, load balancer publié sur le port 8080 de l'hôte
k3d cluster create pulse --agents 2 -p "8080:80@loadbalancer"
kubectl config set-context --current --namespace=pulse

# 2. Image de l'API, copiée dans le containerd de chaque nœud
docker build -t pulse-api:0.1.0 api/
k3d image import pulse-api:0.1.0 -c pulse

# 3. Manifests (le namespace d'abord, car les autres ressources en dépendent)
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/

# 4. Vérifier
kubectl get deploy,rs,pods,svc,endpointslices -o wide
```

Arrêter et relancer sans rien perdre de l'état du cluster (les données Redis, elles, sont perdues car il n'y a pas encore de volume) :

```sh
k3d cluster stop pulse
k3d cluster start pulse
```

## Développer l'API en local

```sh
cd api
uv sync
docker run -d --rm --name pulse-redis -p 6379:6379 redis:8-alpine
uv run fastapi dev src/pulse_api/main.py
```

| Route | Rôle |
|---|---|
| `GET /` | Nom du pod qui répond et compteur partagé dans Redis : rend la répartition de charge visible |
| `GET /healthz` | Liveness : le process répond |
| `GET /readyz` | Readiness : 503 tant que Redis ne répond pas |
| `POST /targets`, `GET /targets`, `GET /targets/{id}`, `DELETE /targets/{id}` | Gestion des cibles |

Configuration par variables d'environnement (préfixe `PULSE_`) : `PULSE_REDIS_URL`, `PULSE_VERSION`,
`PULSE_SERVICE_NAME`. Dans le cluster, elles viennent d'une ConfigMap.

## Structure du dépôt

```
.
├── api/                 # pulse-api : FastAPI + Redis
│   ├── src/pulse_api/   # main.py (routes), config.py (settings), models.py (Pydantic)
│   ├── Dockerfile       # stages uv, base, builder, prod
│   └── pyproject.toml   # dépendances (uv), lockfile uv.lock
├── k8s/                 # manifests écrits à la main
│   ├── namespace.yaml
│   └── redis.yaml       # Deployment + Service
├── ROADMAP.md
└── README.md
```

## Concepts Kubernetes utilisés

| Objet | Rôle | Créé par |
|---|---|---|
| **Namespace** | Espace de noms : isole les noms, les droits et les quotas. N'isole pas le réseau. | nous |
| **Deployment** | « Je veux N pods identiques sur ce modèle » ; gère les mises à jour progressives | nous |
| **ReplicaSet** | Maintient exactement N pods en vie ; un par version du modèle de pod (`pod-template-hash`) | contrôleur Deployment |
| **Pod** | La plus petite unité : un ou plusieurs conteneurs qui partagent une IP | contrôleur ReplicaSet |
| **Service** | IP virtuelle et nom DNS stables devant des pods choisis par leurs labels | nous |
| **EndpointSlice** | Liste des IP des pods prêts derrière un Service | contrôleur EndpointSlice |
| **ConfigMap** | Configuration injectée en variables d'environnement ou en fichiers | nous (à venir) |
| **Ingress** | Règles de routage HTTP (host, chemin) appliquées par Traefik | nous (à venir) |

Les **labels** relient tout : le `selector` d'un Deployment ou d'un Service désigne les pods qui portent
ces labels. Un label qui ne correspond pas, et le Service se retrouve sans endpoint, sans erreur visible.

## Pièges rencontrés

- `# ___` n'est pas un séparateur YAML : entre deux ressources d'un même fichier, il faut une ligne `---`.
- Une indentation décalée range tout un bloc au mauvais endroit (`spec` sous `metadata`).
- Un Service est en `apiVersion: v1` et son `selector` n'a pas de `matchLabels` (contrairement au Deployment).
- Jamais de tag `:latest` avec `k3d image import` : la politique devient `Always` et le kubelet part chercher l'image sur Docker Hub (`ErrImagePull`).
- Après un rebuild, il faut réimporter l'image et changer de tag, sinon aucun pod ne redémarre.
- Le port 80 de l'hôte peut être déjà pris : d'où le `8080:80@loadbalancer`.

## Commandes utiles

```sh
kubectl get pods -o wide -w                      # suivre les pods en direct, avec leur nœud et leur IP
kubectl describe pod <pod>                       # événements : pull d'image, scheduling, crash
kubectl logs -f deploy/pulse-api                 # logs d'un pod du Deployment
kubectl apply --dry-run=server -f k8s/x.yaml     # faire valider un manifest par l'API server sans rien créer
kubectl run -it --rm dns-test --image=redis:8-alpine --restart=Never -- redis-cli -h redis ping
kubectl get --raw /api/v1/namespaces/pulse/pods | head -c 300   # Kubernetes est une API REST
```
