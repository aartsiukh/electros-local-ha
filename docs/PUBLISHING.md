# Публікація на GitHub

Рекомендована назва: `electros-local-ha`. Поточний каталог — підготовлений проєкт, а не вже опублікований репозиторій.

1. Оберіть власника GitHub і створіть репозиторій без додаткових початкових файлів.
2. Запустіть `python3 scripts/prepare_publish.py OWNER/electros-local-ha`. Скрипт запише справжні URL документації та Issues у manifest і codeowner. Це локальна зміна; скрипт нічого не завантажує у GitHub.
3. Перевірте README, metadata і відсутність приватних даних. Не додавайте зняті повні кадри телеметрії, локальні налаштування HA або паролі.
4. Виконайте тести. Повний HA runtime-тест і практичний тест керування ще потрібні; не позначайте preview як стабільне керування.
5. Перед заявою про HACS-сумісність перевірте актуальні вимоги HACS, brand assets та validator. `hacs.json` і структура підготовлені, але ця перевірка не виконана.
6. Лише після рішення власника додайте remote та виконайте push.
7. Позначте `0.2.0b1` як **pre-release** з чесним описом меж перевірки.

Корисні посилання: [вимоги HACS до інтеграцій](https://www.hacs.xyz/docs/publish/integration/), [розробка інтеграцій Home Assistant](https://developers.home-assistant.io/docs/creating_integration_manifest/).

Сценарій перед публікацією:

```sh
python3 scripts/prepare_publish.py OWNER/electros-local-ha
python3 -m unittest discover -s tests -v
git diff
```

Команди публікації навмисно не виконуються автоматично.
