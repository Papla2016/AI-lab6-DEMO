# Матрица модернизации «Опоры дома»

Срез выпуска 66569ba. Доказательства и ограничения доступны по ссылкам в колонке статуса. [План](PRODUCT_PLAN.md#проект-модернизации-для-согласования) задаёт порядок и общие условия. ID ведёт к полному требованию с источником и критерием, статус — к доказательствам в реестре. Здесь указан основной этап проверки, включая регрессию уже реализованных функций. Зависимые сценарии повторяются позднее. Предложенная проверка дополняет исходный критерий. Для организационных работ автоматизируется проверка материалов, решение остаётся за указанными в ТЗ людьми.

| Требование | Приоритет | Статус выпуска 66569ba | Этап | Контрольный пример или проверка для спецификации |
|---|---|---|---|---|
| [REQ-001](REQUIREMENTS.md#L30) | P0 | [PARTIAL](PROGRESS.md#L15) | [M04](PRODUCT_PLAN.md#m04) | Одно событие, два заявления и несколько дел. Номера неизменны после исправления события |
| [REQ-002](REQUIREMENTS.md#L31) | P0 | [PARTIAL](PROGRESS.md#L16) | [M04](PRODUCT_PLAN.md#m04) | Заявитель без статуса получателя не приобретает право на деньги |
| [REQ-003](REQUIREMENTS.md#L32) | P1 | [PARTIAL](PROGRESS.md#L17) | [M04](PRODUCT_PLAN.md#m04) | Истечение, отзыв и смена представителя между подготовкой и отправкой |
| [REQ-004](REQUIREMENTS.md#L33) | P0 | [PARTIAL](PROGRESS.md#L18) | [M03](PRODUCT_PLAN.md#m03) | Матрица девяти ролей, запрет финансового решения администратору и контролёру |
| [REQ-005](REQUIREMENTS.md#L34) | P1 | [PARTIAL](PROGRESS.md#L19) | [M11](PRODUCT_PLAN.md#m11) | Переназначение с прежним сроком и доступной историей |
| [REQ-006](REQUIREMENTS.md#L35) | P1 | [PARTIAL](PROGRESS.md#L20) | [M11](PRODUCT_PLAN.md#m11) | При блокировке владельца срочная задача попадает в очередь перераспределения |
| [REQ-007](REQUIREMENTS.md#L36) | P0 | [DONE](PROGRESS.md#L21) | [M04](PRODUCT_PLAN.md#m04) | Без полиса сохранены номер и список пробелов, повторное открытие формы из реестра |
| [REQ-008](REQUIREMENTS.md#L37) | P0 | [PARTIAL](PROGRESS.md#L22) | [M04](PRODUCT_PLAN.md#m04) | Дата неизвестна, интервал пересекает границу договора, отдельная дата приёма |
| [REQ-009](REQUIREMENTS.md#L38) | P1 | [PARTIAL](PROGRESS.md#L23) | [M04](PRODUCT_PLAN.md#m04) | Две зоны и переход суток без изменения юридической даты |
| [REQ-010](REQUIREMENTS.md#L39) | P0 | [PARTIAL](PROGRESS.md#L24) | [M06](PRODUCT_PLAN.md#m06) | Три помещения и два полиса, исправление адреса не меняет снимок |
| [REQ-011](REQUIREMENTS.md#L40) | P0 | [DONE](PROGRESS.md#L25) | [M02](PRODUCT_PLAN.md#m02) | Точность API и БД, null, обоснованный ноль, недопустимые знак и дробь |
| [REQ-012](REQUIREMENTS.md#L41) | P1 | [TODO](PROGRESS.md#L26) | [M04](PRODUCT_PLAN.md#m04) | Отключение кода после регистрации, чтение истории и отказ нового выбора |
| [REQ-013](REQUIREMENTS.md#L42) | P1 | [PARTIAL](PROGRESS.md#L27) | [M11](PRODUCT_PLAN.md#m11) | Три канала с источником и задачей, неподтверждённый контакт без отправки |
| [REQ-014](REQUIREMENTS.md#L43) | P1 | [PARTIAL](PROGRESS.md#L28) | [M11](PRODUCT_PLAN.md#m11) | Поиск кандидатов по четырём полям, совпадение не закрывает автоматически |
| [REQ-015](REQUIREMENTS.md#L44) | P1 | [TODO](PROGRESS.md#L29) | [M11](PRODUCT_PLAN.md#m11) | Объединение и разделение после назначения выплаты только с финконтролем, связи целы |
| [REQ-016](REQUIREMENTS.md#L45) | P0 | [PARTIAL](PROGRESS.md#L30) | [M04](PRODUCT_PLAN.md#m04) | Параллельная доставка одного ID от одного и разных источников, конфликт хеша |
| [REQ-017](REQUIREMENTS.md#L46) | P1 | [PARTIAL](PROGRESS.md#L31) | [M11](PRODUCT_PLAN.md#m11) | Справочная запись без создания дела, обязательства и резерва |
| [REQ-018](REQUIREMENTS.md#L52) | P0 | [MOCK](PROGRESS.md#L32) | [M06](PRODUCT_PLAN.md#m06) | Версии контракта, успех, отсутствие, неполнота и сбой различимы |
| [REQ-019](REQUIREMENTS.md#L53) | P0 | [DONE](PROGRESS.md#L33) | [M06](PRODUCT_PLAN.md#m06) | Смена действующей редакции договора не меняет старое обоснование |
| [REQ-020](REQUIREMENTS.md#L54) | P0 | [PARTIAL](PROGRESS.md#L34) | [M06](PRODUCT_PLAN.md#m06) | Пограничный период, неопределённый объект, риск и исключение с задачей |
| [REQ-021](REQUIREMENTS.md#L55) | P0 | [PARTIAL](PROGRESS.md#L35) | [M07](PRODUCT_PLAN.md#m07) | Два дела на одном договоре и событии, одна франшиза, общий предел при гонке |
| [REQ-022](REQUIREMENTS.md#L56) | P0 | [DONE](PROGRESS.md#L36) | [M07](PRODUCT_PLAN.md#m07) | Исключение третьей строки с основанием, исходная позиция доступна |
| [REQ-023](REQUIREMENTS.md#L57) | P0 | [PARTIAL](PROGRESS.md#L37) | [M09](PRODUCT_PLAN.md#m09) | Доли с непроверенной частью, контроль суммы и запрет выплаты неподтверждённого |
| [REQ-024](REQUIREMENTS.md#L58) | P1 | [PARTIAL](PROGRESS.md#L38) | [M05](PRODUCT_PLAN.md#m05) | 30/31 файлов, 80 млн байт и +1, повтор, имя, автор, время и SHA-256 |
| [REQ-025](REQUIREMENTS.md#L59) | P1 | [DONE](PROGRESS.md#L39) | [M05](PRODUCT_PLAN.md#m05) | Сверить результаты каждой строки 7/2/1, включая причину отклонения |
| [REQ-026](REQUIREMENTS.md#L60) | P1 | [PARTIAL](PROGRESS.md#L40) | [M05](PRODUCT_PLAN.md#m05) | Переименование, новая версия, отрицательная проверка содержания и допустимая замена |
| [REQ-027](REQUIREMENTS.md#L61) | P1 | [TODO](PROGRESS.md#L41) | [M05](PRODUCT_PLAN.md#m05) | Черновик запроса не запускает ожидание, ответ закрывает только свой пункт |
| [REQ-028](REQUIREMENTS.md#L62) | P0 | [PARTIAL](PROGRESS.md#L42) | [M06](PRODUCT_PLAN.md#m06) | Снимок листа по объектам с источниками, пробелами и автором |
| [REQ-029](REQUIREMENTS.md#L63) | P0 | [PARTIAL](PROGRESS.md#L43) | [M06](PRODUCT_PLAN.md#m06) | Позднее условие после отправки создаёт пересмотр, старый платёж неизменен |
| [REQ-030](REQUIREMENTS.md#L64) | P1 | [PARTIAL](PROGRESS.md#L44) | [M10](PRODUCT_PLAN.md#m10) | В журнале только согласованный внешний текст без внутреннего заключения |
| [REQ-031](REQUIREMENTS.md#L70) | P1 | [PARTIAL](PROGRESS.md#L45) | [M07](PRODUCT_PLAN.md#m07) | Нет подходящего эксперта, назначение координатору, подбор по объекту и профилю |
| [REQ-032](REQUIREMENTS.md#L71) | P1 | [PARTIAL](PROGRESS.md#L46) | [M07](PRODUCT_PLAN.md#m07) | Перенос, отмена и совместный осмотр с основанием, дата регистрации прежняя |
| [REQ-033](REQUIREMENTS.md#L72) | P0 | [DONE](PROGRESS.md#L47) | [M07](PRODUCT_PLAN.md#m07) | Два эксперта на разных объектах одного дела, изоляция полей и материалов |
| [REQ-034](REQUIREMENTS.md#L73) | P0 | [PARTIAL](PROGRESS.md#L48) | [M07](PRODUCT_PLAN.md#m07) | Неосмотренный объект, факт, версия заявителя и фото на конкретную позицию |
| [REQ-035](REQUIREMENTS.md#L74) | P0 | [PARTIAL](PROGRESS.md#L49) | [M07](PRODUCT_PLAN.md#m07) | Два акта и разные итоги эксперта и компании, исключённое остаётся в истории |
| [REQ-036](REQUIREMENTS.md#L75) | P0 | [PARTIAL](PROGRESS.md#L50) | [M07](PRODUCT_PLAN.md#m07) | Цена × количество, износ, расходы, краевые округления и повторный расчёт |
| [REQ-037](REQUIREMENTS.md#L76) | P1 | [TODO](PROGRESS.md#L51) | [M07](PRODUCT_PLAN.md#m07) | Срочная мера и улучшение из одного счёта, два независимых решения |
| [REQ-038](REQUIREMENTS.md#L77) | P0 | [DONE](PROGRESS.md#L52) | [M07](PRODUCT_PLAN.md#m07) | Возврат 235000 → 245000, разница по позициям, запрет перезаписи утверждённого |
| [REQ-039](REQUIREMENTS.md#L83) | P0 | [PARTIAL](PROGRESS.md#L53) | [M08](PRODUCT_PLAN.md#m08) | Три компонента, нет оценки и обоснованный ноль различимы во всех представлениях |
| [REQ-040](REQUIREMENTS.md#L84) | P0 | [PARTIAL](PROGRESS.md#L54) | [M08](PRODUCT_PLAN.md#m08) | Переплата даже ниже 30000 даёт отдельное требование без отрицательного остатка |
| [REQ-041](REQUIREMENTS.md#L85) | P0 | [PARTIAL](PROGRESS.md#L55) | [M08](PRODUCT_PLAN.md#m08) | Откат одной части переноса, затем обратная операция с обеими датами |
| [REQ-042](REQUIREMENTS.md#L86) | P0 | [DONE](PROGRESS.md#L56) | [M09](PRODUCT_PLAN.md#m09) | Один эффект при повторе подтверждения разными процессами и после перезапуска |
| [REQ-043](REQUIREMENTS.md#L87) | P0 | [DONE](PROGRESS.md#L57) | [M08](PRODUCT_PLAN.md#m08) | Четыре разные величины в карточке до и после исполнения |
| [REQ-044](REQUIREMENTS.md#L88) | P1 | [PARTIAL](PROGRESS.md#L58) | [M12](PRODUCT_PLAN.md#m12) | Возврат не стирает оплату, неизвестное поступление в отдельной очереди |
| [REQ-045](REQUIREMENTS.md#L89) | P1 | [DONE](PROGRESS.md#L59) | [M08](PRODUCT_PLAN.md#m08) | Дата действия до регистрации и раздельное отражение в двух срезах |
| [REQ-046](REQUIREMENTS.md#L90) | P0 | [PARTIAL](PROGRESS.md#L60) | [M08](PRODUCT_PLAN.md#m08) | Изменение матрицы между этапами, дробление связанных дел не обходит лимит |
| [REQ-047](REQUIREMENTS.md#L91) | P0 | [PARTIAL](PROGRESS.md#L61) | [M08](PRODUCT_PLAN.md#m08) | Автор с ролью согласующего, истёкшая делегация и рост суммы блокируются |
| [REQ-048](REQUIREMENTS.md#L92) | P0 | [PARTIAL](PROGRESS.md#L62) | [M08](PRODUCT_PLAN.md#m08) | Частичное согласование, возврат, мотивированный отказ, распоряжение в пределах решения |
| [REQ-049](REQUIREMENTS.md#L93) | P1 | [PARTIAL](PROGRESS.md#L63) | [M09](PRODUCT_PLAN.md#m09) | Повторная сверка одного разрыва создаёт единственную задачу |
| [REQ-050](REQUIREMENTS.md#L94) | P0 | [PARTIAL](PROGRESS.md#L64) | [M09](PRODUCT_PLAN.md#m09) | Повтор намерения после потери HTTP-ответа и новый законный транш той же суммы |
| [REQ-051](REQUIREMENTS.md#L95) | P0 | [DONE](PROGRESS.md#L65) | [M09](PRODUCT_PLAN.md#m09) | Замена одного из двух счетов, запрет проверки автором и отправки старой версии |
| [REQ-052](REQUIREMENTS.md#L96) | P0 | [PARTIAL](PROGRESS.md#L66) | [M09](PRODUCT_PLAN.md#m09) | Несовершеннолетний, представитель и отзыв после проверки до отправки |
| [REQ-053](REQUIREMENTS.md#L97) | P0 | [MOCK](PROGRESS.md#L67) | [M09](PRODUCT_PLAN.md#m09) | Разрыв после технического приёма, сверка по стабильному ключу без новой оплаты |
| [REQ-054](REQUIREMENTS.md#L98) | P0 | [DONE](PROGRESS.md#L68) | [M09](PRODUCT_PLAN.md#m09) | Чужой ID, версия, сумма, валюта и противоречивый результат без второго движения |
| [REQ-055](REQUIREMENTS.md#L99) | P1 | [PARTIAL](PROGRESS.md#L69) | [M09](PRODUCT_PLAN.md#m09) | Отмена до исполнения, опоздавший успех и возврат после исполнения |
| [REQ-056](REQUIREMENTS.md#L100) | P1 | [PARTIAL](PROGRESS.md#L70) | [M09](PRODUCT_PLAN.md#m09) | Пауза транспорта, повтор с тем же ключом и полная история попыток |
| [REQ-057](REQUIREMENTS.md#L106) | P0 | [PARTIAL](PROGRESS.md#L71) | [M10](PRODUCT_PLAN.md#m10) | Отдельный запрет закрытия на каждую незавершённую причину с указанием объекта |
| [REQ-058](REQUIREMENTS.md#L107) | P1 | [PARTIAL](PROGRESS.md#L72) | [M10](PRODUCT_PLAN.md#m10) | Замена шаблона и сбой доставки сохраняют исходный текст, адрес и дату решения |
| [REQ-059](REQUIREMENTS.md#L108) | P0 | [PARTIAL](PROGRESS.md#L73) | [M10](PRODUCT_PLAN.md#m10) | Архив допускает обоснованную опечатку, существенное изменение требует этапа |
| [REQ-060](REQUIREMENTS.md#L109) | P0 | [DONE](PROGRESS.md#L74) | [M10](PRODUCT_PLAN.md#m10) | Номер и ссылки после пересмотра, старые задания не открываются |
| [REQ-061](REQUIREMENTS.md#L110) | P0 | [PARTIAL](PROGRESS.md#L75) | [M10](PRODUCT_PLAN.md#m10) | Старый акт повторён дословно и с перестановкой строк, отдельно новый ущерб 9000 |
| [REQ-062](REQUIREMENTS.md#L111) | P1 | [PARTIAL](PROGRESS.md#L76) | [M12](PRODUCT_PLAN.md#m12) | Несколько оплат и должников, ожидаемая сумма не отражается как поступление |
| [REQ-063](REQUIREMENTS.md#L112) | P1 | [PARTIAL](PROGRESS.md#L77) | [M12](PRODUCT_PLAN.md#m12) | Одно поступление на несколько требований, сторно, контроль предела при гонке |
| [REQ-064](REQUIREMENTS.md#L113) | P2 | [TODO](PROGRESS.md#L78) | [M12](PRODUCT_PLAN.md#m12) | Перенос заседания одного из двух процессов не меняет второй |
| [REQ-065](REQUIREMENTS.md#L114) | P2 | [TODO](PROGRESS.md#L79) | [M12](PRODUCT_PLAN.md#m12) | Сохранены интервал, допущения, уверенность и дата обновления оценки |
| [REQ-066](REQUIREMENTS.md#L115) | P1 | [PARTIAL](PROGRESS.md#L80) | [M10](PRODUCT_PLAN.md#m10) | Независимый разбор по позиции, автор старого расчёта не проверяет себя |
| [REQ-067](REQUIREMENTS.md#L116) | P1 | [PARTIAL](PROGRESS.md#L81) | [M10](PRODUCT_PLAN.md#m10) | Сравнение двух актов и повторная проверка получателя в момент ответа |
| [REQ-068](REQUIREMENTS.md#L117) | P2 | [TODO](PROGRESS.md#L82) | [M12](PRODUCT_PLAN.md#m12) | Несколько замечаний по делу, возражение, исправление без правки финансов |
| [REQ-069](REQUIREMENTS.md#L118) | P1 | [PARTIAL](PROGRESS.md#L83) | [M10](PRODUCT_PLAN.md#m10) | Материал с правильным именем без проверки содержания не даёт допуска |
| [REQ-070](REQUIREMENTS.md#L119) | P1 | [PARTIAL](PROGRESS.md#L84) | [M11](PRODUCT_PLAN.md#m11) | Разделение двух ошибочных связей, исторический состав до и после |
| [REQ-071](REQUIREMENTS.md#L120) | P1 | [PARTIAL](PROGRESS.md#L85) | [M09](PRODUCT_PLAN.md#m09) | Один файл и счёт на несколько дел, частичное распределение и права каждой связи |
| [REQ-072](REQUIREMENTS.md#L121) | P1 | [PARTIAL](PROGRESS.md#L86) | [M05](PRODUCT_PLAN.md#m05) | Опись с разрывом и проверкой исключённых полей во всех вложенных структурах |
| [REQ-073](REQUIREMENTS.md#L122) | P0 | [PARTIAL](PROGRESS.md#L87) | [M03](PRODUCT_PLAN.md#m03) | Блокировка и переименование автора, историческое имя доступно |
| [REQ-074](REQUIREMENTS.md#L128) | P1 | [PARTIAL](PROGRESS.md#L88) | [M11](PRODUCT_PLAN.md#m11) | Счётчики задач каждого состояния равны размерам соответствующих выборок |
| [REQ-075](REQUIREMENTS.md#L129) | P1 | [PARTIAL](PROGRESS.md#L89) | [M11](PRODUCT_PLAN.md#m11) | Нагрузка по людям, назначениям и делам, раскрытие каждой метрики |
| [REQ-076](REQUIREMENTS.md#L130) | P1 | [PARTIAL](PROGRESS.md#L90) | [M13](PRODUCT_PLAN.md#m13) | Разные даты регистрации, решения и оплаты, пересмотр не добавляет заявление |
| [REQ-077](REQUIREMENTS.md#L131) | P1 | [PARTIAL](PROGRESS.md#L91) | [M13](PRODUCT_PLAN.md#m13) | Баланс начальный плюс движения равен конечному по каждой валюте и компоненту |
| [REQ-078](REQUIREMENTS.md#L132) | P1 | [DONE](PROGRESS.md#L92) | [M13](PRODUCT_PLAN.md#m13) | Позднее движение даёт расшифрованную разницу, сохранённый срез воспроизводится |
| [REQ-079](REQUIREMENTS.md#L133) | P2 | [TODO](PROGRESS.md#L93) | [M13](PRODUCT_PLAN.md#m13) | Длительный экспорт, отмена, истечение ссылки и одновременная оплата |
| [REQ-080](REQUIREMENTS.md#L134) | P1 | [TODO](PROGRESS.md#L94) | [M07](PRODUCT_PLAN.md#m07) | Доступ подрядчика по внешнему ID до срока, частичная приёмка и повтор |
| [REQ-081](REQUIREMENTS.md#L135) | P1 | [TODO](PROGRESS.md#L95) | [M09](PRODUCT_PLAN.md#m09) | Смешанный пакет, статусы по строкам, ошибочная валюта и повтор счёта |
| [REQ-082](REQUIREMENTS.md#L136) | P0 | [PARTIAL](PROGRESS.md#L96) | [M03](PRODUCT_PLAN.md#m03) | Проверки отдел × роль × назначение × объект × поле для выдачи и агрегатов |
| [REQ-083](REQUIREMENTS.md#L137) | P1 | [TODO](PROGRESS.md#L97) | [M03](PRODUCT_PLAN.md#m03) | Исключение только в пределах объекта, причины и времени, проверка после истечения |
| [REQ-084](REQUIREMENTS.md#L138) | P0 | [PARTIAL](PROGRESS.md#L98) | [M03](PRODUCT_PLAN.md#m03) | Неизменность следа, версия, чтения, отказы и отсутствие секретов в логах |
| [REQ-085](REQUIREMENTS.md#L139) | P2 | [PARTIAL](PROGRESS.md#L99) | [M03](PRODUCT_PLAN.md#m03) | Сквозной вход, дополнительный фактор и сервисная учётная запись с узкими правами |
| [REQ-086](REQUIREMENTS.md#L140) | P1 | [DONE](PROGRESS.md#L100) | [M03](PRODUCT_PLAN.md#m03) | Замер прекращения двух открытых сессий при блокировке |
| [REQ-087](REQUIREMENTS.md#L141) | P1 | [DONE](PROGRESS.md#L101) | [M10](PRODUCT_PLAN.md#m10) | Журнал example.invalid с адресом и текстом, сетевой доставки нет |
| [REQ-088](REQUIREMENTS.md#L147) | P2 | [PARTIAL](PROGRESS.md#L102) | [M15](PRODUCT_PLAN.md#m15) | Реальный реестр и точный поиск на полном согласованном профиле, p95 ≤ 2 с для поиска по номеру |
| [REQ-089](REQUIREMENTS.md#L148) | P2 | [TODO](PROGRESS.md#L103) | [M09](PRODUCT_PLAN.md#m09) | Переполнение очереди, видимый остаток, порядок по документу и отсутствие потерь |
| [REQ-090](REQUIREMENTS.md#L149) | P1 | [PARTIAL](PROGRESS.md#L104) | [M06](PRODUCT_PLAN.md#m06) | Отключение источника договора или хранилища, черновик доступен, решение блокируется |
| [REQ-091](REQUIREMENTS.md#L150) | P2 | [PARTIAL](PROGRESS.md#L105) | [M15](PRODUCT_PLAN.md#m15) | Согласованная опись БД, объектов, шаблонов и маршрутов, секреты отдельно |
| [REQ-092](REQUIREMENTS.md#L151) | P2 | [PARTIAL](PROGRESS.md#L106) | [M15](PRODUCT_PLAN.md#m15) | Чистый контур, проверка остатков, ссылок, очереди и отсутствия повторной отправки |
| [REQ-093](REQUIREMENTS.md#L152) | P2 | [PARTIAL](PROGRESS.md#L107) | [M15](PRODUCT_PLAN.md#m15) | По журналу учения измерить RPO ≤ 2 ч и RTO ≤ 8 ч для приёма |
| [REQ-094](REQUIREMENTS.md#L153) | P2 | [TODO](PROGRESS.md#L108) | [M14](PRODUCT_PLAN.md#m14) | Валидатор полноты карты полей, перечень исключений и подтверждение владельца |
| [REQ-095](REQUIREMENTS.md#L154) | P2 | [TODO](PROGRESS.md#L109) | [M14](PRODUCT_PLAN.md#m14) | Повтор пакета и повреждённая строка, протокол по каждому ID |
| [REQ-096](REQUIREMENTS.md#L155) | P2 | [TODO](PROGRESS.md#L110) | [M14](PRODUCT_PLAN.md#m14) | Репетиция заморозки, сверки и возврата в чтение архива с владельцем |
| [REQ-097](REQUIREMENTS.md#L156) | P1 | [DONE](PROGRESS.md#L111) | [M16](PRODUCT_PLAN.md#m16) | Чистый запуск по инструкции, проверка ролей, схем и контрактов |
| [REQ-098](REQUIREMENTS.md#L157) | P2 | [PARTIAL](PROGRESS.md#L112) | [M16](PRODUCT_PLAN.md#m16) | Воспроизводимые упражнения для каждой роли и отдельный журнал участия |
| [REQ-099](REQUIREMENTS.md#L158) | P2 | [TODO](PROGRESS.md#L113) | [M16](PRODUCT_PLAN.md#m16) | Проверка комплектности досье допуска и отдельное решение комиссии |
| [REQ-100](REQUIREMENTS.md#L159) | P2 | [PARTIAL](PROGRESS.md#L114) | [M16](PRODUCT_PLAN.md#m16) | По инструкции воспроизвести тревогу очереди и восстановление, акт передачи |
| [REQ-101](REQUIREMENTS.md#L160) | P0 | [DONE](PROGRESS.md#L115) | [M01](PRODUCT_PLAN.md#m01) | Четыре контрольных дела через API, соседний набор не изменён |
| [REQ-102](REQUIREMENTS.md#L161) | P0 | [DONE](PROGRESS.md#L116) | [M01](PRODUCT_PLAN.md#m01) | Проверить комплектность протокола по 17 тестам и 8 шагам на версии поставки |
| [REQ-103](REQUIREMENTS.md#L276) | P1 | [PARTIAL](PROGRESS.md#L117) | [M11](PRODUCT_PLAN.md#m11) | Ошибочное сообщение ищется по номеру и причине, решения о выплате нет |
| [REQ-104](REQUIREMENTS.md#L277) | P1 | [PARTIAL](PROGRESS.md#L118) | [M11](PRODUCT_PLAN.md#m11) | Передача по продукту и территории, подтверждение срочного, история на дату |
| [REQ-105](REQUIREMENTS.md#L278) | P0 | [PARTIAL](PROGRESS.md#L119) | [M04](PRODUCT_PLAN.md#m04) | Несколько выгодоприобретателей и объектов, смена имени без смешения заметок |
| [REQ-106](REQUIREMENTS.md#L279) | P1 | [TODO](PROGRESS.md#L120) | [M07](PRODUCT_PLAN.md#m07) | Две валюты, источник и дата курса, при отсутствии курса сложение блокируется |
| [REQ-107](REQUIREMENTS.md#L280) | P0 | [PARTIAL](PROGRESS.md#L121) | [M04](PRODUCT_PLAN.md#m04) | Команда обновления с ожидаемой версией, хеши исходников и конфликт повтора |
| [REQ-108](REQUIREMENTS.md#L281) | P1 | [PARTIAL](PROGRESS.md#L122) | [M11](PRODUCT_PLAN.md#m11) | Два сообщения супругов и новое событие через месяц, предупреждение без списаний |
| [REQ-109](REQUIREMENTS.md#L282) | P0 | [DONE](PROGRESS.md#L123) | [M09](PRODUCT_PLAN.md#m09) | 0,625 и 0,375, копейка последней строке после её подтверждения, расходы отдельно |
| [REQ-110](REQUIREMENTS.md#L283) | P1 | [PARTIAL](PROGRESS.md#L124) | [M05](PRODUCT_PLAN.md#m05) | Исключение с основанием, подпись на версии, ограниченный доступ к скрытому файлу |
| [REQ-111](REQUIREMENTS.md#L284) | P0 | [PARTIAL](PROGRESS.md#L125) | [M06](PRODUCT_PLAN.md#m06) | Два поздних приложения, одно применимо, отдельный вывод и последствия для суммы |
| [REQ-112](REQUIREMENTS.md#L285) | P0 | [PARTIAL](PROGRESS.md#L126) | [M07](PRODUCT_PLAN.md#m07) | Повтор набора не удваивает позиции и расходы, отзыв доступа после акта |
| [REQ-113](REQUIREMENTS.md#L286) | P1 | [PARTIAL](PROGRESS.md#L127) | [M07](PRODUCT_PLAN.md#m07) | Удалённый осмотр, ограничение, переименование фото и новая подписанная версия |
| [REQ-114](REQUIREMENTS.md#L287) | P1 | [TODO](PROGRESS.md#L128) | [M08](PRODUCT_PLAN.md#m08) | Порог существенности и давности по версии правила, выборка без оценки |
| [REQ-115](REQUIREMENTS.md#L288) | P0 | [PARTIAL](PROGRESS.md#L129) | [M08](PRODUCT_PLAN.md#m08) | Недостаток одного компонента откатывает всё, документ и валюта воспроизводимы |
| [REQ-116](REQUIREMENTS.md#L289) | P0 | [PARTIAL](PROGRESS.md#L130) | [M08](PRODUCT_PLAN.md#m08) | Два связанных требования ведут к эскалации, сохранены основание и версия |
| [REQ-117](REQUIREMENTS.md#L290) | P1 | [PARTIAL](PROGRESS.md#L131) | [M09](PRODUCT_PLAN.md#m09) | Один разрыв, срок, исполнитель, версия решения и предпросмотр массового действия |
| [REQ-118](REQUIREMENTS.md#L291) | P1 | [TODO](PROGRESS.md#L132) | [M10](PRODUCT_PLAN.md#m10) | Возврат закрытия за день, отдельный спор и перенос расхода с основанием |
| [REQ-119](REQUIREMENTS.md#L292) | P1 | [TODO](PROGRESS.md#L133) | [M09](PRODUCT_PLAN.md#m09) | Ручное подтверждение без документа отклонено, поздний результат передан на разбор |
| [REQ-120](REQUIREMENTS.md#L293) | P0 | [PARTIAL](PROGRESS.md#L134) | [M10](PRODUCT_PLAN.md#m10) | Выбранный вопрос, отклонение нового счёта и новая версия при отмене отказа |
| [REQ-121](REQUIREMENTS.md#L294) | P1 | [TODO](PROGRESS.md#L135) | [M12](PRODUCT_PLAN.md#m12) | Снижение с обоснованием, неизвестная доля, просрочка без начисления |
| [REQ-122](REQUIREMENTS.md#L295) | P2 | [TODO](PROGRESS.md#L136) | [M12](PRODUCT_PLAN.md#m12) | Два процесса, подтверждение юристом, сверхлимит только после решения руководителя |
| [REQ-123](REQUIREMENTS.md#L296) | P1 | [PARTIAL](PROGRESS.md#L137) | [M10](PRODUCT_PLAN.md#m10) | Два вывода по разным вопросам, повтор и смена адресата связаны с ответом |
| [REQ-124](REQUIREMENTS.md#L297) | P2 | [TODO](PROGRESS.md#L138) | [M12](PRODUCT_PLAN.md#m12) | Три замечания, раздельный счёт дел и нарушений, возможный дубль передан финансам |
| [REQ-125](REQUIREMENTS.md#L298) | P1 | [PARTIAL](PROGRESS.md#L139) | [M10](PRODUCT_PLAN.md#m10) | Снимок доказательств на допуске отличается от поступивших позже |
| [REQ-126](REQUIREMENTS.md#L299) | P1 | [TODO](PROGRESS.md#L140) | [M11](PRODUCT_PLAN.md#m11) | 20 ветровых и 2 ошибочных обращения, обезличенный текст и 20 адресных результатов |
| [REQ-127](REQUIREMENTS.md#L300) | P0 | [DONE](PROGRESS.md#L141) | [M09](PRODUCT_PLAN.md#m09) | До распределения закрытие блокируется, 12000 погашены по 7000 и 5000 независимо от нового состава события |
| [REQ-128](REQUIREMENTS.md#L301) | P1 | [PARTIAL](PROGRESS.md#L142) | [M05](PRODUCT_PLAN.md#m05) | Разрыв и восстановление по хешу на трёх версиях с двумя согласующими и получателями |
| [REQ-129](REQUIREMENTS.md#L302) | P1 | [TODO](PROGRESS.md#L143) | [M11](PRODUCT_PLAN.md#m11) | Изменение календаря с просмотром влияния, старый срок виден на дату |
| [REQ-130](REQUIREMENTS.md#L303) | P1 | [PARTIAL](PROGRESS.md#L144) | [M13](PRODUCT_PLAN.md#m13) | Три дела разных периодов, нераспределённые поступления, новая версия после коррекции |
| [REQ-131](REQUIREMENTS.md#L304) | P0 | [PARTIAL](PROGRESS.md#L145) | [M09](PRODUCT_PLAN.md#m09) | Сбой на границе приёма, сверка перед продолжением, без ручной правки БД |
| [REQ-132](REQUIREMENTS.md#L305) | P0 | [PARTIAL](PROGRESS.md#L146) | [M03](PRODUCT_PLAN.md#m03) | Сбой доступа во время редактирования, изоляция черновика и аудит чувствительных операций |
| [REQ-133](REQUIREMENTS.md#L306) | P2 | [PARTIAL](PROGRESS.md#L147) | [M15](PRODUCT_PLAN.md#m15) | Приём и оплата на фоне экспорта, полной очереди и отказа хранилища |
| [REQ-134](REQUIREMENTS.md#L307) | P2 | [PARTIAL](PROGRESS.md#L148) | [M15](PRODUCT_PLAN.md#m15) | Поздний результат после копии, до сверки ноль отправок, зафиксировано разрешение |
| [REQ-135](REQUIREMENTS.md#L308) | P2 | [TODO](PROGRESS.md#L149) | [M14](PRODUCT_PLAN.md#m14) | Подмена получателя при одинаковом итоге выявляется построчно, общий файл сверяется |
| [REQ-136](REQUIREMENTS.md#L309) | P2 | [PARTIAL](PROGRESS.md#L150) | [M01](PRODUCT_PLAN.md#m01) | Дефект двойного исполнения блокирует выпуск, старую формулу можно повторить |
| [REQ-137](REQUIREMENTS.md#L310) | P0 | [DONE](PROGRESS.md#L151) | [M01](PRODUCT_PLAN.md#m01) | Шесть ролевых связей на дело, опись с авторами, сброс пакета с аудитом |
| [REQ-138](REQUIREMENTS.md#L311) | P1 | [TODO](PROGRESS.md#L152) | [M16](PRODUCT_PLAN.md#m16) | Проверка версий справочников и полномочий, подписанное решение владельца |
