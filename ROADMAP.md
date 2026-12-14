# Pulse : feuille de route

Pulse est un monitoring d'uptime découpé en services. Chaque étape ajoute un service et une notion Kubernetes.

## Étape 0 : premier cluster (session 1)
- [ ] Cluster k3d `pulse` : 1 serveur + 2 agents
- [ ] `pulse-api` (FastAPI + Redis) : Dockerfile, image importée avec `k3d image import`
- [ ] Manifests à la main : Namespace, Deployment et Service (api + redis), ConfigMap, Ingress
- [ ] `curl http://pulse.localhost:8080` répond via l'Ingress Traefik
- [ ] 3 réplicas : des noms de pods différents à chaque requête
- [ ] Self-healing : un pod supprimé renaît

## Étape 1 : checker
- [ ] Worker qui sonde les cibles (HTTP, TCP, DNS) et écrit les résultats
- [ ] Communication entre services par DNS interne

## Étape 2 : fiabilité
- [ ] Liveness et readiness probes (`/healthz`, `/readyz`)
- [ ] Requests et limits CPU/mémoire

## Étape 3 : persistance
- [ ] Postgres en StatefulSet avec PersistentVolumeClaim
- [ ] Secret pour les identifiants
- [ ] Redis persistant

## Étape 4 : ordonnancement et scaling
- [ ] Scheduler en CronJob
- [ ] File de travail (Redis Streams) consommée par les checkers
- [ ] HorizontalPodAutoscaler sur les checkers

## Étape 5 : alertes et status page
- [ ] Notifications (webhook, Discord, email)
- [ ] Front de status page

## Étape 6 : observabilité
- [ ] Endpoint `/metrics`, Prometheus, Grafana

## Étape 7 : sécurité
- [ ] NetworkPolicy, ServiceAccount, RBAC
- [ ] Authentification de l'API (clé d'API ou token via `Depends`) et propriétaire par cible : obligatoire avant toute exposition hors localhost
- [ ] Protection SSRF du checker : refuser les cibles qui résolvent vers des IP privées, loopback ou link-local (169.254.169.254), y compris après redirection

## Étape 8 : packaging
- [ ] Kustomize (overlays dev et prod), puis chart Helm

## Étape 9 : production
- [ ] k3s sur un VPS ou un Raspberry Pi
- [ ] Argo CD (GitOps), cert-manager et Let's Encrypt, vrai domaine
- [ ] CI GitHub Actions (lint, build, push d'image)
