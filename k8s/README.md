# Домашний стенд AutoCheck

После слияния в `main` GitHub Actions публикует проверенные версии в ветках `home-release` трёх репозиториев. Argo CD следит за этими ветками и рендерит Helm-чарт. Для развёртывания не нужны входящие подключения к серверу, ключи SSH в Actions или общий GitHub PAT.

| Репозиторий | Условие публикации | Результат |
| --- | --- | --- |
| backend | Proto, Lint, Test, Vulncheck, Integration E2E и три сборки образов | SHA для образов API, worker и migrate в GHCR |
| frontend | Установка зависимостей, lint, сборка и тесты | Архив SPA, SHA коммита с архивом и SHA-256 файла |
| infra | Проверки Compose и Helm | Ветка с проверенной версией чарта |

API выполняет миграции из своего релиза перед запуском. Воркер обновляется после готовности API. Загрузчик фронтенда проверяет хеш архива и кэширует его на томе. Для API и фронтенда Kubernetes сохраняет старый под, пока новый не пройдёт проверку готовности. Миграции должны сохранять совместимость с предыдущей версией API и воркером. Воркер, базы и мониторинг обновляются по одному экземпляру с возможным перерывом. Ошибка запуска новой версии требует исправления или возврата к предыдущему коду через PR.

## Устройство стенда

В каталоге `autocheck` находится чарт приложения. В `platform` лежат настройки отдельного начального развёртывания. Изменения системных служб, политик, секретов и самого Argo CD применяются администратором отдельно. Не запускайте этот чарт на пустой БД Keycloak без предварительного импорта realm.

1. На одном узле K3s с именем `homeserver` установите Helm-релизы Argo CD и Traefik с файлами `platform/argo.yaml` и `platform/traefik.yaml`. Встроенные Traefik и ServiceLB в этом варианте отключены. Для Traefik используется класс `traefik`.
2. Вне GitOps подготовьте каталоги в `/var/lib/autocheck` и восстановите данные PostgreSQL 18, Keycloak и SeaweedFS из согласованной копии. Имя узла и пути заданы в `platform/storage.py`. Для новых каталогов Grafana, Prometheus и site нужны права записи для соответствующих UID или групп. Размеры local PV описывают ёмкость, квоты на общей файловой системе они не задают.
3. Выполните `python3 k8s/platform/storage.py | kubectl apply -f -` и `kubectl apply -f k8s/platform/policy.yaml`. Все PV имеют режим Retain. Для первоначального импорта настроек запустите `platform/import-settings.py` из каталога существующего стенда с рабочим `docker compose config` и файлом `infra/deploy/seaweedfs/s3.json`. Скрипт создаёт секреты только один раз. После изменения секретов нужно перезапустить использующие их поды.
4. Создайте дашборд из корня infra командой `python3 k8s/platform/dashboard.py | kubectl apply -f -`. Он содержит панели Prometheus. Для логов используйте K9s. Установите отдельный rootless Docker для песочницы по образцу `platform/autocheck-runner.service`, адаптируйте UID и заранее загрузите образы языков в этот Docker. Воркеру нужен сокет `/run/autocheck-runner/docker.sock`. Проверяйте доступ к нему после перезапуска демона.
5. После публикации трёх веток примените `kubectl apply -f k8s/platform/application.yaml`. Когда сервисы созданы и порты Compose свободны, выполните `bash k8s/platform/loopback.sh` от имени пользователя с включённым linger. Он привяжет порты только к localhost. Если ClusterIP изменились, обновите привязки и перезапустите соответствующие пользовательские proxy-службы.

## Проверка и восстановление

```bash
kubectl -n argocd get application autocheck
kubectl -n autocheck get pods,pvc,ingress
kubectl -n autocheck logs deploy/api -c migrate --tail=20
curl -fsS http://127.0.0.1:8080/readyz
k9s -n autocheck
```

Ожидаются `Synced`, `Healthy`, восемь готовых подов и шесть томов в состоянии `Bound`. При ошибке сначала проверьте Actions для `main`, затем события в Argo CD. Прямые изменения ресурсов могут быть перезаписаны self-heal. Автоматическое удаление ресурсов по исчезновению из Git отключено. Для отката кода верните изменение через PR. Перед восстановлением старой базы сохраните актуальные данные и проверьте совместимость схемы. Не запускайте старый Compose параллельно с рабочим стендом.

## Очередь и автоскейлинг на одном узле

До шага 5 установите KEDA и пользовательский slice системного менеджера
systemd для UID rootless Docker. Для уже работающего стенда обновите
AppProject и Application до синхронизации чарта. Эти ресурсы находятся
за пределами namespace приложения.

```bash
helm upgrade --install keda keda --repo https://kedacore.github.io/charts \
  --version 2.21.2 --namespace keda --create-namespace \
  --set watchNamespace=autocheck --wait --timeout 15m
install -Dm644 k8s/platform/autocheck.slice ~/.config/systemd/user/autocheck.slice
systemctl --user daemon-reload
systemctl --user start autocheck.slice
systemctl --user show autocheck.slice -p CPUQuotaPerSecUSec -p MemoryMax
kubectl apply -f k8s/platform/application.yaml
```

Контейнеры заданий входят в autocheck.slice через SANDBOX_CGROUP_PARENT.
Нужны cgroup v2, драйвер systemd, делегирование cpu и memory пользователю
и backend с поддержкой этого параметра. Для самого Docker daemon и компонентов
Kubernetes нужны ресурсы сверх указанного бюджета. Общий предел песочниц
составляет 6 CPU и 8 ГиБ. Каждый из 1–4 воркеров ограничен 500m и 1 ГиБ.
В сумме при четырёх воркерах это 8 CPU и 12 ГиБ. Отдельные пулы playground
и генераций используют те же лимиты. На сервере должен быть включён linger.

Один воркер обслуживает две посылки. KEDA читает общее число ожидающих
и выполняемых проверок, выбирая максимум по репликам для каждого состояния.
При сокращении работает окно стабилизации 90 секунд и снимается максимум
одна реплика за 30 секунд. Argo CD оставляет поле replicas контроллеру HPA.
Если метрики недоступны, проверьте доступ KEDA к Prometheus и состояние DNS.
Графики и оповещения доступны в Grafana на /d/judge-capacity и в Prometheus
на /alerts. Внешние получатели не настроены.

```bash
kubectl -n autocheck get scaledobject,hpa,deployment
kubectl -n autocheck describe scaledobject judge
systemctl --user status autocheck.slice
```
