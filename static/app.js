(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const I18N = {
    ru: {
      brand_aria: "Контур · прогноз технического обслуживания", ranking_aria: "Топ устройств по риску отказа", temp_chart_aria: "График температуры", vib_chart_aria: "График вибрации", current_chart_aria: "График тока двигателя", shap_chart_aria: "График факторов риска", period_label: "Период графика",
      date_label: "Дата прогноза", shop_filter: "Цех", type_filter: "Тип оборудования", filter_all: "Все", eyebrow: "РАННЕЕ ОБНАРУЖЕНИЕ НЕИСПРАВНОСТЕЙ", page_title: "Состояние оборудования", page_subtitle: "Риск отказа в ближайшие 7 дней по данным датчиков", model_status: "Локальная модель", model_ready: "АКТИВНА", model_not_ready: "НЕ ГОТОВА",
      stat_assets: "Проверено устройств", stat_assets_note: "на выбранную дату", stat_critical: "Критический риск", stat_critical_note: "в рейтинге топ‑10 · от 70%", stat_elevated: "Повышенный риск", stat_elevated_note: "в рейтинге топ‑10 · 40–69%", stat_threat: "Главная угроза дня", stat_threat_note: "максимальный прогноз риска",
      ranking_eyebrow: "ПРИОРИТЕТНЫЙ СПИСОК", ranking_title: "Топ‑10 для осмотра", ranking_subtitle: "Сначала устройства с наибольшей вероятностью отказа", filter_scope: "Фильтры применяются к показанному топ‑10", clear_filters: "Сбросить", detail_eyebrow: "ДИАГНОСТИЧЕСКАЯ КАРТОЧКА", select_asset: "Выберите устройство", asset_label: "Устройство", empty_detail: "Выберите устройство из рейтинга, чтобы открыть карточку прогноза.", no_rows: "По выбранным фильтрам устройств нет.", loading: "Загружаем прогнозы…", count: (n) => `${n} из 10 устройств`, new_device: "Новое устройство", shop: "Цех", rank: "РАНГ", risk_title: "РИСК ОТКАЗА · 7 ДНЕЙ", critical: "Критический", elevated: "Повышенный", normal_risk: "Норма", chart_trend: "Тренд датчиков", chart_trend_note: "История, расчётная норма и ремонты", chart_temperature: "Температура", chart_vibration: "Вибрация", chart_current: "Ток двигателя", actual: "Показание", normal_line: "Норма", date_axis: "Дата", temp_axis: "Температура, °C", vib_axis: "Вибрация, мм/с", current_axis: "Ток, A", period_label: "Период графика", repair: "Ремонт", no_history: "Нет истории за выбранный период",
      shap_title: "Факторы риска", shap_subtitle: "Вклад факторов в оценку модели", raised: "Повышает риск", lowered: "Снижает риск", shap_axis: "Вклад в риск, п.п.", shap_unit: "п.п.", no_shap: "Для этой даты нет факторов SHAP", comparison_label: "Было → Стало",
      footer: "Демо работает локально. Прогноз помогает спланировать осмотр и не заменяет инженерную диагностику.", load_error: "Не удалось загрузить прогнозы.", model_load_error: "Модель или локальный кэш прогноза не готовы. Сначала подготовьте артефакты модели.", detail_error: "Не удалось открыть диагностику устройства.", language_label: "Язык", table_heading: "Рейтинг риска", unseen: "Новое", local_data: "ДАННЫЕ НА ЭТОМ УСТРОЙСТВЕ"
    },
    kk: {
      brand_aria: "Контур · болжамды техникалық қызмет", ranking_aria: "Істен шығу қаупі бойынша құрылғылар тізімі", temp_chart_aria: "Температура графигі", vib_chart_aria: "Діріл графигі", current_chart_aria: "Қозғалтқыш тогының графигі", shap_chart_aria: "Қауіп факторларының графигі", period_label: "График кезеңі",
      date_label: "Болжам күні", shop_filter: "Цех", type_filter: "Жабдық түрі", filter_all: "Барлығы", eyebrow: "АҚАУЛАРДЫ ЕРТЕ АНЫҚТАУ", page_title: "Жабдық күйі", page_subtitle: "Датчик деректері бойынша алдағы 7 күндегі істен шығу қаупі", model_status: "Жергілікті модель", model_ready: "БЕЛСЕНДІ", model_not_ready: "ДАЙЫН ЕМЕС",
      stat_assets: "Тексерілген құрылғы", stat_assets_note: "таңдалған күнге", stat_critical: "Қауіпті деңгей", stat_critical_note: "үздік 10 рейтингте · 70%-дан", stat_elevated: "Жоғары қауіп", stat_elevated_note: "үздік 10 рейтингте · 40–69%", stat_threat: "Күннің басты қаупі", stat_threat_note: "ең жоғары болжанған қауіп",
      ranking_eyebrow: "БАСЫМ ТІЗІМ", ranking_title: "Тексеруге арналған үздік 10", ranking_subtitle: "Істен шығу ықтималдығы ең жоғары құрылғылар", filter_scope: "Сүзгілер көрсетілген үздік 10 тізіміне қолданылады", clear_filters: "Тазарту", detail_eyebrow: "ДИАГНОСТИКАЛЫҚ КАРТОЧКА", select_asset: "Құрылғыны таңдаңыз", asset_label: "Құрылғы", empty_detail: "Диагностиканы ашу үшін рейтингтен құрылғыны таңдаңыз.", no_rows: "Таңдалған сүзгілер бойынша құрылғы жоқ.", loading: "Болжамдар жүктелуде…", count: (n) => `10 құрылғының ${n}`, new_device: "Жаңа құрылғы", shop: "Цех", rank: "РЕТІ", risk_title: "ІСТЕН ШЫҒУ ҚАУПІ · 7 КҮН", critical: "Қауіпті", elevated: "Жоғары", normal_risk: "Қалыпты", chart_trend: "Датчиктер динамикасы", chart_trend_note: "Тарих, есептік норма және жөндеу", chart_temperature: "Температура", chart_vibration: "Діріл", chart_current: "Қозғалтқыш тогы", actual: "Көрсеткіш", normal_line: "Норма", date_axis: "Күн", temp_axis: "Температура, °C", vib_axis: "Діріл, мм/с", current_axis: "Ток, A", period_label: "График кезеңі", repair: "Жөндеу", no_history: "Таңдалған кезеңде тарих жоқ",
      shap_title: "Қауіп факторлары", shap_subtitle: "Модель бағасына факторлардың үлесі", raised: "Қауіпті арттырады", lowered: "Қауіпті азайтады", shap_axis: "Қауіпке үлесі, пайыздық тармақ", shap_unit: "п.т.", no_shap: "Бұл күнге SHAP факторлары жоқ", comparison_label: "Бұрын → Кейін",
      footer: "Демо жергілікті жұмыс істейді. Болжам тексеруді жоспарлауға көмектеседі, инженерлік диагностиканы алмастырмайды.", load_error: "Болжамдарды жүктеу мүмкін болмады.", model_load_error: "Модель немесе жергілікті болжам кэші дайын емес. Алдымен модель артефактілерін дайындаңыз.", detail_error: "Құрылғы диагностикасын ашу мүмкін болмады.", language_label: "Тіл", table_heading: "Қауіп рейтингі", unseen: "Жаңа", local_data: "ОСЫ ҚҰРЫЛҒЫДАҒЫ ДЕРЕКТЕР"
    }
  };
  Object.assign(I18N.ru, {
    brand_subtitle: "Промышленная аналитика", workspace_kicker: "РАБОЧЕЕ ПРОСТРАНСТВО", profile_section_title: "Профиль сотрудника", priority_section_title: "Приоритетный список", forecasts_section_title: "Прогнозы по типам оборудования", device_section_title: "Карточка прогноза", employee_photo_aria: "Фото сотрудника не задано", footer: "Factory Pulse · локальная платформа обслуживания промышленного оборудования",
    nav_profile: "Профиль", nav_priority: "Приоритетный список", nav_forecasts: "Прогнозы", nav_device: "Карточка прогноза", local_mode: "Локальный режим", open_menu: "Открыть меню", close_menu: "Закрыть меню",
    profile_eyebrow: "ЛИЧНЫЙ ПРОФИЛЬ", employee_name_label: "ФИО сотрудника", employee_missing: "Профиль сотрудника не настроен", position_label: "Должность", position_missing: "Не указана", efficiency_label: "Оценка эффективности", efficiency_missing: "Нет данных", shift_label: "Статус смены", shift_missing: "Не назначена",
    company_eyebrow: "МЕСТО РАБОТЫ", company_heading: "Предприятие", company_subtitle: "Организация и рабочая зона сотрудника", not_configured: "Не настроено", enterprise_label: "Название предприятия", enterprise_missing: "Предприятие не указано", enterprise_note: "Добавьте рабочую организацию в профиль", location_label: "Регион и локация", location_missing: "Не указаны", workshops_label: "Цеха и участки", workshops_missing: "Не назначены", work_mode_label: "Режим работы и сменность", work_mode_missing: "Не указаны", enterprise_status_label: "Статус предприятия", enterprise_status_missing: "Нет данных", profile_data_note: "Персональные и корпоративные сведения в текущем демо-проекте не подключены. Здесь отображаются только заданные данные.",
    priority_list_heading: "Осмотр и обслуживание", priority_list_note: "Сверху — устройства с наибольшей вероятностью отказа", asset_column: "УСТРОЙСТВО", fault_column: "НЕИСПРАВНОСТЬ И ПОЯСНЕНИЕ", risk_column: "РИСК · 7 ДНЕЙ", explanation_ru_label: "RU", explanation_kk_label: "KK", fault_code: "Код", equipment_motor: "Электродвигатель", equipment_pump: "Насос", equipment_fan: "Вентилятор", equipment_gearbox: "Редуктор", select_date_first: "Выберите дату для загрузки списка.",
    forecast_eyebrow: "ПРОГНОЗЫ ПО ТИПАМ ОБОРУДОВАНИЯ", forecast_title: "Обзор оборудования", forecast_subtitle: "Выберите тип оборудования, чтобы посмотреть агрегаты и их риск отказа", forecast_horizon_note: "Модель выдаёт общую вероятность отказа на 7-дневный горизонт. Отдельные вероятности для каждого дня не рассчитываются.", forecast_units_count: (n) => `${n} единиц`, forecast_max_risk: "Максимальный риск · 7 дней", forecast_back: "Все виды оборудования", forecast_assets_count: (n) => `${n} агрегатов`, forecast_category_summary: "На выбранную дату · максимальный риск {risk}", forecast_fault: "Ожидаемая неисправность", forecast_horizon: "Календарь 7-дневного горизонта", forecast_horizon_note_card: "Оценка риска относится ко всему окну 7 дней; отдельные дневные оценки модель не выдаёт.", forecast_open_detail: "Открыть карточку", forecast_error: "Не удалось загрузить прогнозы по типам оборудования.", forecast_empty: "Для выбранной даты оборудования нет.", forecast_assets_empty: "Нет агрегатов этого типа на выбранную дату.",
    diagnostic_intro: "Состояние по данным датчиков и локальной модели", prediction_caption: "ПРОГНОЗ НА 7 ДНЕЙ",
  });
  Object.assign(I18N.kk, {
    brand_subtitle: "Өнеркәсіптік аналитика", workspace_kicker: "ЖҰМЫС КЕҢІСТІГІ", profile_section_title: "Қызметкер профилі", priority_section_title: "Басым тізім", forecasts_section_title: "Жабдық түрлері бойынша болжамдар", device_section_title: "Болжам картасы", employee_photo_aria: "Қызметкер фотосы берілмеген", footer: "Factory Pulse · өнеркәсіптік жабдыққа қызмет көрсетудің жергілікті платформасы",
    nav_profile: "Профиль", nav_priority: "Басым тізім", nav_forecasts: "Болжамдар", nav_device: "Болжам картасы", local_mode: "Жергілікті режим", open_menu: "Мәзірді ашу", close_menu: "Мәзірді жабу",
    profile_eyebrow: "ЖЕКЕ ПРОФИЛЬ", employee_name_label: "Қызметкердің аты-жөні", employee_missing: "Қызметкер профилі бапталмаған", position_label: "Лауазымы", position_missing: "Көрсетілмеген", efficiency_label: "Тиімділік бағасы", efficiency_missing: "Дерек жоқ", shift_label: "Ауысым күйі", shift_missing: "Тағайындалмаған",
    company_eyebrow: "ЖҰМЫС ОРНЫ", company_heading: "Кәсіпорын", company_subtitle: "Қызметкердің ұйымы мен жұмыс аймағы", not_configured: "Бапталмаған", enterprise_label: "Кәсіпорын атауы", enterprise_missing: "Кәсіпорын көрсетілмеген", enterprise_note: "Жұмыс орнын профильге қосыңыз", location_label: "Өңір және орналасуы", location_missing: "Көрсетілмеген", workshops_label: "Цехтар мен учаскелер", workshops_missing: "Тағайындалмаған", work_mode_label: "Жұмыс тәртібі және ауысым", work_mode_missing: "Көрсетілмеген", enterprise_status_label: "Кәсіпорын күйі", enterprise_status_missing: "Дерек жоқ", profile_data_note: "Бұл демо-жобада қызметкер мен кәсіпорын туралы жеке деректер қосылмаған. Мұнда тек берілген мәліметтер көрсетіледі.",
    priority_list_heading: "Тексеру және қызмет көрсету", priority_list_note: "Тізімнің басында істен шығу ықтималдығы жоғары құрылғылар", asset_column: "ҚҰРЫЛҒЫ", fault_column: "АҚАУ ЖӘНЕ ТҮСІНДІРМЕ", risk_column: "ҚАУІП · 7 КҮН", explanation_ru_label: "RU", explanation_kk_label: "KK", fault_code: "Код", equipment_motor: "Электр қозғалтқышы", equipment_pump: "Сорғы", equipment_fan: "Желдеткіш", equipment_gearbox: "Редуктор", select_date_first: "Тізімді жүктеу үшін күнді таңдаңыз.",
    forecast_eyebrow: "ЖАБДЫҚ ТҮРЛЕРІ БОЙЫНША БОЛЖАМ", forecast_title: "Жабдыққа шолу", forecast_subtitle: "Агрегаттар мен олардың істен шығу қаупін көру үшін жабдық түрін таңдаңыз", forecast_horizon_note: "Модель 7 күндік кезеңге арналған жалпы істен шығу ықтималдығын береді. Әр күнге жеке ықтималдық есептелмейді.", forecast_units_count: (n) => `${n} бірлік`, forecast_max_risk: "Ең жоғары қауіп · 7 күн", forecast_back: "Барлық жабдық түрі", forecast_assets_count: (n) => `${n} агрегат`, forecast_category_summary: "Таңдалған күн · ең жоғары қауіп {risk}", forecast_fault: "Болжанатын ақау", forecast_horizon: "7 күндік кезең күнтізбесі", forecast_horizon_note_card: "Қауіп бағасы бүкіл 7 күндік кезеңге қатысты; модель жеке күндік бағаларды бермейді.", forecast_open_detail: "Карточканы ашу", forecast_error: "Жабдық түрлері бойынша болжамдарды жүктеу мүмкін болмады.", forecast_empty: "Таңдалған күнге жабдық жоқ.", forecast_assets_empty: "Таңдалған күні бұл түрге жататын агрегат жоқ.",
    diagnostic_intro: "Датчиктер деректері мен жергілікті модельге негізделген күй", prediction_caption: "7 КҮНГЕ БОЛЖАМ",
  });
  Object.assign(I18N.ru, {
    forecast_endpoint_missing: "Этот сервер не знает маршрут /api/forecasts. Перезапустите приложение из корня проекта.",
    forecast_error_status: "Ошибка API:", forecast_error_network: "Не удалось связаться с API:", forecast_item_risk: "Риск отказа за 7 дней",
    passport_state: "Состояние сейчас", passport_model: "Модель", model_unspecified: "Не указана в метаданных", passport_specs: "Характеристики", nominal_power: "Номинальная мощность", nominal_rpm: "Номинальная скорость", passport_workshop: "Цех / участок", last_inspection: "Последняя проверка", inspection_unavailable: "Не указана в источниках", last_failure: "Последняя поломка", failure_unavailable: "Нет данных о зафиксированных отказах", last_repair: "Последний ремонт по счётчику", repair_unavailable: "Нет данных", forecast_open_detail: "Прогноз на 7 дней",
    retry: "Повторить", api_error: "Запрос не выполнен:", ai_calc_title: "Выполняется расчёт ИИ", ai_calc_subtitle: "Запрашиваем локальную модель для выбранного устройства", ai_progress_label: "Ход расчёта ИИ",
    ai_stage_1: "Сбор телеметрии датчиков за последние 30 дней...", ai_stage_2: "Расчёт вероятности отказа на горизонте 7 дней (CatBoost / XGBoost)...", ai_stage_3: "Определение класса неисправности и SHAP-факторов влияния...",
  });
  Object.assign(I18N.kk, {
    forecast_endpoint_missing: "Бұл сервер /api/forecasts маршрутын білмейді. Қолданбаны жоба түбірінен қайта іске қосыңыз.",
    forecast_error_status: "API қатесі:", forecast_error_network: "API-мен байланысу мүмкін болмады:", forecast_item_risk: "7 күндегі істен шығу қаупі",
    passport_state: "Қазіргі күйі", passport_model: "Моделі", model_unspecified: "Метадеректерде көрсетілмеген", passport_specs: "Сипаттамалары", nominal_power: "Номиналды қуаты", nominal_rpm: "Номиналды айналымы", passport_workshop: "Цех / учаске", last_inspection: "Соңғы тексеру", inspection_unavailable: "Дереккөздерде көрсетілмеген", last_failure: "Соңғы істен шығу", failure_unavailable: "Тіркелген істен шығулар туралы дерек жоқ", last_repair: "Есептегіш бойынша соңғы жөндеу", repair_unavailable: "Дерек жоқ", forecast_open_detail: "7 күндік болжам",
    retry: "Қайталау", api_error: "Сұрау орындалмады:", ai_calc_title: "ЖИ есебі орындалып жатыр", ai_calc_subtitle: "Таңдалған құрылғы үшін жергілікті модельге сұрау жіберілуде", ai_progress_label: "ЖИ есебінің барысы",
    ai_stage_1: "Соңғы 30 күндегі датчиктер телеметриясын жинау...", ai_stage_2: "7 күндік көкжиекте істен шығу ықтималдығын есептеу...", ai_stage_3: "Ақау түрін және әсер етуші SHAP-факторларды анықтау...",
  });
  const FAULTS = {
    bearing_wear: { ru: "Износ подшипника", kk: "Мойынтіректің тозуы" }, imbalance: { ru: "Дисбаланс ротора", kk: "Ротор теңгерімсіздігі" }, misalignment: { ru: "Несоосность валов", kk: "Біліктердің сәйкессіздігі" },
    winding_overheat: { ru: "Перегрев обмотки", kk: "Ораманың қызып кетуі" }, lubrication_loss: { ru: "Потеря смазки", kk: "Майлаудың жетіспеуі" }, overload: { ru: "Перегрузка", kk: "Артық жүктеме" }, cavitation: { ru: "Кавитация насоса", kk: "Сорғы кавитациясы" }, healthy: { ru: "Норма", kk: "Қалыпты жұмыс" }
  };
  const state = { lang: localStorage.getItem("pm-lang") === "kk" ? "kk" : "ru", date: "", asset: "", items: [], visibleItems: [], forecasts: null, selectedType: "", detail: null, meta: null, ready: null, charts: [], shapChart: null, days: 30, activeTab: "profile" };
  const AI_CALC_MIN_MS = 2000;
  const AI_CALC_MAX_MS = 6000;
  let activePrediction = null;
  const t = (key) => I18N[state.lang][key] ?? key;
  const locale = () => state.lang === "ru" ? "ru-RU" : "kk-KZ";
  const number = (value, digits = 1) => new Intl.NumberFormat(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(Number(value));
  const pct = (value) => `${number(Number(value) * 100, 1)}%`;
  const className = (code) => FAULTS[code]?.[state.lang] || (state.lang === "ru" ? "Неисправность" : "Ақау");
  const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
  function paintAiProgress(selection, ratio) {
    if (activePrediction !== selection || !selection.animated) return;
    const progress = clamp(ratio, 0, 1);
    selection.ratio = progress;
    const stageIndex = progress >= 1 ? 2 : progress < .34 ? 0 : progress < .72 ? 1 : 2;
    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const percent = progress >= 1 ? 100 : reduceMotion ? [8, 43, 78][stageIndex] : progress * 100;
    selection.progress = percent;
    const panel = $("ai-calculation");
    panel.hidden = false;
    $("ai-calc-percent").textContent = `${Math.round(percent)}%`;
    $("ai-progress-fill").style.width = `${percent}%`;
    document.querySelector(".ai-progress-track").setAttribute("aria-valuenow", String(Math.round(percent)));
    document.querySelectorAll("[data-ai-stage]").forEach((node, index) => {
      const status = index < stageIndex ? "complete" : index === stageIndex ? "current" : "upcoming";
      node.className = `ai-stage ${status}`;
      if (status === "current") node.setAttribute("aria-current", "step"); else node.removeAttribute("aria-current");
    });
  }
  function animateAiProgress(selection, now) {
    if (activePrediction !== selection) return;
    const elapsed = Math.max(0, now - selection.startedAt);
    const ratio = clamp(elapsed / selection.duration, 0, 1);
    paintAiProgress(selection, ratio);
    if (ratio < 1) selection.frame = requestAnimationFrame((time) => animateAiProgress(selection, time));
    else selection.frame = null;
  }
  function stopPrediction(selection) {
    if (selection.frame != null) cancelAnimationFrame(selection.frame);
    if (selection.delayTimer != null) clearTimeout(selection.delayTimer);
    selection.releaseDelay?.();
    selection.controller.abort();
  }
  function cancelPendingPrediction(restore = true) {
    const selection = activePrediction;
    if (!selection) return;
    activePrediction = null;
    stopPrediction(selection);
    if (selection.animated) {
      $("ai-calculation").hidden = true;
      $("ai-calculation").setAttribute("aria-busy", "false");
      if (restore) {
        state.detail = null;
        $("detail-body").hidden = true;
        $("empty").hidden = false;
        $("empty").textContent = t("empty_detail");
      }
    }
  }
  function finishPrediction(selection) {
    if (activePrediction !== selection) return false;
    activePrediction = null;
    if (selection.frame != null) cancelAnimationFrame(selection.frame);
    if (selection.delayTimer != null) clearTimeout(selection.delayTimer);
    $("ai-calculation").hidden = true;
    $("ai-calculation").setAttribute("aria-busy", "false");
    return true;
  }
  function equipmentKind(type) {
    const value = String(type || "").toLowerCase();
    if (value.includes("pump") || value.includes("насос")) return "pump";
    if (value.includes("fan") || value.includes("вентил")) return "fan";
    if (value.includes("gear") || value.includes("редукт")) return "gearbox";
    return "motor";
  }
  function equipmentIcon(type, large = false) {
    const kind = equipmentKind(type);
    const drawings = {
      motor: '<rect x="8" y="11" width="23" height="18" rx="3"/><path d="M31 16h4v8h-4M12 8v3m15-3v3M12 29v3m15-3v3M15 16v8m5-8v8m5-8v8"/>',
      pump: '<path d="M7 28h27M11 28V17h11v11M22 20h7l4 4v4M11 17l6-7 5 7"/><circle cx="17" cy="20" r="3"/><path d="M6 32h30"/>',
      fan: '<circle cx="20" cy="20" r="14"/><circle cx="20" cy="20" r="2.5"/><path d="M20 17c-1-7 0-9 3-9 3 1 2 6-1 10m1 4c6 2 8 4 6 7-2 2-7-1-8-5m-3 0c-5 4-8 4-9 1-1-3 4-6 8-5"/>',
      gearbox: '<path d="M7 13h26v17H7zM11 9h18v4H11zM11 30v3m18-3v3"/><circle cx="20" cy="21.5" r="5"/><path d="M20 14v3m0 9v3m-7.5-7.5h3m9 0h3m-13-5 2 2m6 6 2 2m0-10-2 2m-6 6-2 2"/>'
    };
    return `<svg class="machine-icon ${large ? "machine-icon-large" : ""} ${kind}" viewBox="0 0 40 40" aria-hidden="true">${drawings[kind]}</svg>`;
  }
  function showTab(name, focus = false) {
    if (!["profile", "priority", "forecasts", "device"].includes(name)) return;
    if (name !== state.activeTab && activePrediction?.animated) cancelPendingPrediction();
    state.activeTab = name;
    document.querySelectorAll("[data-tab]").forEach((button) => {
      const active = button.dataset.tab === name;
      button.classList.toggle("is-active", active); button.setAttribute("aria-current", active ? "page" : "false");
      if (active && focus) button.focus();
    });
    document.querySelectorAll("[data-panel]").forEach((panel) => {
      const active = panel.dataset.panel === name;
      panel.hidden = !active; panel.classList.toggle("is-active", active);
      if (active) { panel.classList.remove("tab-enter"); void panel.offsetWidth; panel.classList.add("tab-enter"); }
    });
    if (name === "device") requestAnimationFrame(() => [...state.charts, state.shapChart].filter(Boolean).forEach((chart) => chart.resize()));
    $("section-title").textContent = t(`${name}_section_title`);
    document.title = `Factory Pulse · ${t(`${name}_section_title`)}`;
  }
  async function api(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
      const body = await response.text();
      let detail = body;
      try { const parsed = JSON.parse(body); detail = parsed.detail || parsed.message || body; } catch (_) { /* Keep the response body as the reason. */ }
      throw new Error(`HTTP ${response.status}${detail ? ` — ${String(detail).slice(0, 240)}` : ""}`);
    }
    return response.json();
  }
  function apiFailure(error) {
    const message = String(error?.message || error || "");
    if (message.startsWith("HTTP ")) return `${t("forecast_error_status")} ${message}`;
    if (message.startsWith("Не удалось связаться") || message.startsWith("API-мен байланысу")) return message;
    return `${t("api_error")} ${message || t("forecast_error")}`;
  }
  function retryMarkup(action, error, assetId = "") {
    const label = t("retry");
    return `<div class="api-error" role="alert"><p>${esc(apiFailure(error))}</p><button type="button" class="button-secondary" data-retry="${esc(action)}"${assetId ? ` data-asset="${esc(assetId)}"` : ""}>${esc(label)}</button></div>`;
  }
  function shopName(value) {
    const raw = String(value ?? "");
    const match = raw.match(/(?:shop|цех)[\s_-]*(\d+)/i);
    return match ? `${t("shop")} ${match[1]}` : `${t("shop")} ${raw.replace(/[_-]+/g, " ")}`;
  }
  function riskLevel(value) { return value >= .7 ? "critical" : value >= .4 ? "elevated" : "normal"; }
  function riskLevelName(value) { return t(riskLevel(value) === "normal" ? "normal_risk" : riskLevel(value)); }
  function applyLanguage() {
    document.documentElement.lang = state.lang;
    document.title = `Factory Pulse · ${t(`${state.activeTab}_section_title`)}`;
    document.querySelectorAll("[data-i18n]").forEach((element) => { element.textContent = t(element.dataset.i18n); });
    document.querySelectorAll("[aria-label]").forEach((element) => { const key = element.dataset.i18nAria; if (key) element.setAttribute("aria-label", t(key)); });
    document.querySelector(".language")?.setAttribute("aria-label", t("language_label"));
    document.querySelector(".nav-brand")?.setAttribute("aria-label", "Factory Pulse");
    document.querySelector(".nav-drawer")?.setAttribute("aria-label", state.lang === "ru" ? "Навигация Factory Pulse" : "Factory Pulse навигациясы");
    document.querySelector(".ranking-list")?.setAttribute("aria-label", t("ranking_aria"));
    document.querySelector(".period-toggle")?.setAttribute("aria-label", t("period_label"));
    $("temperature-chart").setAttribute("aria-label", t("temp_chart_aria")); $("vibration-chart").setAttribute("aria-label", t("vib_chart_aria"));
    $("current-chart").setAttribute("aria-label", t("current_chart_aria")); $("shap-chart").setAttribute("aria-label", t("shap_chart_aria"));
    $("section-title").textContent = t(`${state.activeTab}_section_title`);
    const edge = $("nav-edge"); edge.setAttribute("aria-label", t(edge.getAttribute("aria-expanded") === "true" ? "close_menu" : "open_menu"));
    $("lang-ru").classList.toggle("active", state.lang === "ru"); $("lang-kk").classList.toggle("active", state.lang === "kk");
    $("lang-ru").setAttribute("aria-pressed", String(state.lang === "ru")); $("lang-kk").setAttribute("aria-pressed", String(state.lang === "kk"));
    $("date").setAttribute("aria-label", t("date_label")); $("forecast-date").setAttribute("aria-label", t("date_label")); $("shop-filter").setAttribute("aria-label", t("shop_filter")); $("type-filter").setAttribute("aria-label", t("type_filter")); $("asset-select").setAttribute("aria-label", t("asset_label"));
    if (state.items.length) { populateFilters(); renderRows(); renderKpis(); }
    if (state.meta) populateAssetSelect();
    if (state.detail) renderDetail(state.detail);
    if (state.forecasts) renderForecasts();
    if (activePrediction?.animated) paintAiProgress(activePrediction, activePrediction.ratio || 0);
  }
  function fillSelect(select, values, selected, labelFor) {
    const all = document.createElement("option"); all.value = ""; all.textContent = t("filter_all");
    select.replaceChildren(all);
    values.forEach((value) => { const option = document.createElement("option"); option.value = value; option.textContent = labelFor(value); select.append(option); });
    select.value = values.includes(selected) ? selected : "";
  }
  function populateFilters() {
    const shops = [...new Set(state.items.map((item) => String(item.shop ?? "")))].sort();
    const types = [...new Set(state.items.map((item) => String(item.asset_type ?? "")))].sort();
    fillSelect($("shop-filter"), shops, $("shop-filter").value, (value) => shopName(value));
    fillSelect($("type-filter"), types, $("type-filter").value, (value) => {
      const row = state.items.find((item) => String(item.asset_type) === value);
      return state.lang === "ru" ? row?.asset_type_label_ru || value.replace(/[_-]/g, " ") : row?.asset_type_label_kk || value.replace(/[_-]/g, " ");
    });
  }
  function populateAssetSelect() {
    const ids = state.meta?.assets || [];
    const unseen = new Set(state.meta?.unseen_assets || []);
    const select = $("asset-select"); select.replaceChildren();
    ids.forEach((id) => { const option = document.createElement("option"); option.value = id; option.textContent = unseen.has(id) ? `${id} · ${t("new_device")}` : id; select.append(option); });
    select.value = state.asset || ids[0] || "";
  }
  function filteredItems() {
    const shop = $("shop-filter").value; const type = $("type-filter").value;
    return state.items.filter((item) => (!shop || String(item.shop ?? "") === shop) && (!type || String(item.asset_type ?? "") === type));
  }
  function renderKpis() {
    const items = state.items;
    $("n-critical").textContent = String(items.filter((item) => Number(item.risk_7d) >= .7).length);
    $("n-elevated").textContent = String(items.filter((item) => Number(item.risk_7d) >= .4 && Number(item.risk_7d) < .7).length);
    const threat = items[0];
    $("n-threat").textContent = threat ? `${threat.asset_id} · ${pct(threat.risk_7d)}` : "—";
    $("threat-note").textContent = threat ? className(threat.fault_type) : t("stat_threat_note");
  }
  function formatPassportDate(value) {
    return new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(`${value}T00:00:00Z`));
  }
  function renderForecasts() {
    if (!state.forecasts) return;
    const groups = state.forecasts.groups || [];
    const selected = groups.find((group) => group.asset_type === state.selectedType);
    if (state.selectedType && !selected) state.selectedType = "";
    const activeGroup = state.selectedType ? selected : null;
    $("forecast-step-categories").hidden = Boolean(activeGroup);
    $("forecast-step-assets").hidden = !activeGroup;
    $("forecast-types").innerHTML = groups.length ? groups.map((group) => {
      const risk = clamp(Number(group.max_risk_7d) || 0, 0, 1); const level = riskLevel(risk);
      const label = state.lang === "ru" ? group.asset_type_label_ru : group.asset_type_label_kk;
      return `<button class="forecast-type-card" type="button" data-forecast-type="${esc(group.asset_type)}" aria-label="${esc(label)} · ${esc(t("forecast_units_count")(group.asset_count))} · ${esc(pct(risk))}">
        <span class="forecast-type-icon ${equipmentKind(group.asset_type)}">${equipmentIcon(group.asset_type, true)}</span>
        <span class="forecast-type-copy"><b>${esc(label)}</b><small>${esc(t("forecast_units_count")(group.asset_count))}</small></span>
        <span class="forecast-type-risk"><small>${esc(t("forecast_max_risk"))}</small><b class="forecast-risk-value ${level}">${pct(risk)}</b></span>
        <span class="forecast-open-mark" aria-hidden="true">›</span>
      </button>`;
    }).join("") : `<div class="empty-state forecast-empty">${esc(t("forecast_empty"))}</div>`;
    if (!activeGroup) return;
    const categoryLabel = state.lang === "ru" ? activeGroup.asset_type_label_ru : activeGroup.asset_type_label_kk;
    const maxRisk = clamp(Number(activeGroup.max_risk_7d) || 0, 0, 1);
    $("forecast-selected-icon").className = `forecast-type-icon ${equipmentKind(activeGroup.asset_type)}`;
    $("forecast-selected-icon").innerHTML = equipmentIcon(activeGroup.asset_type, true);
    $("forecast-selected-title").textContent = categoryLabel;
    $("forecast-selected-summary").textContent = `${t("forecast_assets_count")(activeGroup.asset_count)} · ${t("forecast_category_summary").replace("{risk}", pct(maxRisk))}`;
    $("forecast-assets").innerHTML = activeGroup.items?.length ? activeGroup.items.map((item) => {
      const risk = clamp(Number(item.risk_7d) || 0, 0, 1); const level = riskLevel(risk);
      const typeLabel = state.lang === "ru" ? item.asset_type_label_ru : item.asset_type_label_kk;
      const model = item.asset_model || t("model_unspecified");
      const specs = [
        item.nominal_power_kw == null ? "" : `${t("nominal_power")}: ${number(item.nominal_power_kw, 2)} kW`,
        item.nominal_rpm == null ? "" : `${t("nominal_rpm")}: ${number(item.nominal_rpm, 0)} rpm`
      ].filter(Boolean).join(" · ");
      const status = item[`current_status_${state.lang}`] || riskLevelName(risk);
      const inspection = item.last_inspection_date ? formatPassportDate(item.last_inspection_date) : t("inspection_unavailable");
      const failure = item.last_failure_date ? formatPassportDate(item.last_failure_date) : t("failure_unavailable");
      const repair = item.last_repair_date ? formatPassportDate(item.last_repair_date) : t("repair_unavailable");
      const inspectionNote = item[`last_inspection_note_${state.lang}`] || "";
      const failureNote = item[`last_failure_note_${state.lang}`] || "";
      return `<article class="forecast-asset-card passport-card">
        <header class="passport-head"><span class="equipment-mini ${equipmentKind(item.asset_type)}">${equipmentIcon(item.asset_type)}</span><div class="forecast-asset-identity"><b>${esc(item.asset_id)}${item.is_unseen ? ` <span class="new-badge">${esc(t("new_device"))}</span>` : ""}</b><small>${esc(typeLabel || categoryLabel)}</small></div><div class="forecast-asset-risk"><small>${esc(t("forecast_item_risk"))}</small><b class="forecast-risk-value ${level}">${pct(risk)}</b></div></header>
        <div class="passport-status ${level}"><span>${esc(t("passport_state"))}</span><b>${esc(status)}</b></div>
        <dl class="passport-fields">
          <div><dt>${esc(t("passport_model"))}</dt><dd>${esc(model)}</dd>${specs ? `<small>${esc(specs)}</small>` : ""}</div>
          <div><dt>${esc(t("passport_workshop"))}</dt><dd>${esc(shopName(item.workshop || item.shop))}</dd></div>
          <div><dt>${esc(t("last_inspection"))}</dt><dd title="${esc(inspectionNote)}">${esc(inspection)}</dd></div>
          <div><dt>${esc(t("last_failure"))}</dt><dd title="${esc(failureNote)}">${esc(failure)}</dd></div>
          <div><dt>${esc(t("last_repair"))}</dt><dd>${esc(repair)}</dd></div>
        </dl>
        <div class="forecast-fault-line passport-fault"><span class="fault-chip ${level}">${esc(className(item.fault_type))}</span><small>${esc(t("fault_code"))}: ${esc(String(item.fault_type || "healthy").toUpperCase())}</small></div>
        <button class="button-primary forecast-open-detail" type="button" data-open-asset="${esc(item.asset_id)}">${esc(t("forecast_open_detail"))}<span aria-hidden="true">→</span></button>
      </article>`;
    }).join("") : `<div class="empty-state forecast-empty">${esc(t("forecast_assets_empty"))}</div>`;
  }
  async function refreshForecasts() {
    if (!state.date) return;
    $("forecast-types").innerHTML = `<div class="loading-state"><span class="spinner"></span>${esc(t("loading"))}</div>`;
    try {
      state.forecasts = await api(`/api/forecasts?date=${encodeURIComponent(state.date)}`);
      renderForecasts();
    } catch (error) {
      state.forecasts = null;
      const message = String(error?.message || "");
      const reason = message.startsWith("HTTP 404") ? `${t("forecast_endpoint_missing")} · ${message}` : error;
      $("forecast-types").innerHTML = retryMarkup("forecasts", reason);
    }
  }
  function renderRows() {
    const items = filteredItems().slice().sort((a, b) => Number(b.risk_7d) - Number(a.risk_7d)); state.visibleItems = items;
    $("count").textContent = t("count")(items.length);
    $("ranking-empty").hidden = items.length !== 0; $("ranking-empty").textContent = t("no_rows");
    $("rows").hidden = items.length === 0;
    $("rows").innerHTML = items.map((item, index) => {
      const risk = clamp(Number(item.risk_7d) || 0, 0, 1); const level = riskLevel(risk);
      const type = state.lang === "ru" ? item.asset_type_label_ru : item.asset_type_label_kk;
      const selected = state.asset === item.asset_id;
      const brief = (value) => { const text = String(value || ""); return text.length > 126 ? `${text.slice(0, 123).trimEnd()}…` : text; };
      const kind = equipmentKind(item.asset_type);
      return `<button class="device-row ${selected ? "selected" : ""}" type="button" role="listitem" data-asset="${esc(item.asset_id)}" aria-current="${selected ? "true" : "false"}" aria-label="${esc(item.asset_id)} · ${esc(className(item.fault_type))} · ${pct(risk)}">
        <span class="row-rank">${String(index + 1).padStart(2, "0")}</span><span class="equipment-mini ${kind}">${equipmentIcon(item.asset_type)}</span>
        <span class="row-main"><span class="row-title"><b>${esc(item.asset_id)}</b>${item.is_unseen ? `<span class="new-badge">${esc(t("new_device"))}</span>` : ""}</span><span class="row-meta">${esc(type || "")} <i>·</i> ${esc(shopName(item.shop))}</span><span class="progress-track"><i class="progress-fill ${level}" style="width:${(risk * 100).toFixed(1)}%"></i></span></span>
        <span class="row-diagnosis"><span class="fault-chip ${level}">${esc(className(item.fault_type))}</span><small class="fault-code">${esc(t("fault_code"))}: ${esc(String(item.fault_type || "healthy").toUpperCase())}</small><span class="row-explanations"><span title="${esc(item.explanation_ru || "")}"><b>RU</b>${esc(brief(item.explanation_ru))}</span><span title="${esc(item.explanation_kk || "")}"><b>KK</b>${esc(brief(item.explanation_kk))}</span></span></span>
        <span class="row-result"><b class="risk-number ${level}">${pct(risk)}</b><span class="risk-label-small">${esc(riskLevelName(risk))}</span></span>
      </button>`;
    }).join("");
    $("rows").querySelectorAll("[data-asset]").forEach((button) => button.addEventListener("click", () => selectAsset(button.dataset.asset, true)));
  }
  function applyFilters() {
    renderRows();
    if (state.visibleItems.length && !state.visibleItems.some((item) => item.asset_id === state.asset)) selectAsset(state.visibleItems[0].asset_id, false);
    else if (!state.visibleItems.length && state.asset) { state.asset = ""; state.detail = null; $("detail-body").hidden = true; $("empty").hidden = false; $("empty").textContent = t("no_rows"); }
  }
  function renderRiskStatus(risk) {
    const level = riskLevel(Number(risk)); $("risk-big").className = `risk-value ${level}`;
    $("risk-status").className = `risk-status ${level}`; $("risk-status").textContent = riskLevelName(Number(risk));
    $("fault-chip").className = `fault-chip large ${level}`;
  }
  function renderDetail(data) {
    if (!data?.current) return;
    const current = data.current; state.detail = data;
    $("empty").hidden = true; $("detail-body").hidden = false;
    $("asset-title").textContent = current.asset_id;
    const type = state.lang === "ru" ? current.asset_type_label_ru : current.asset_type_label_kk;
    $("asset-meta").textContent = `${shopName(current.shop)} · ${type || ""}${data.is_unseen ? ` · ${t("new_device")}` : ""}`;
    $("asset-select").value = current.asset_id;
    $("risk-big").textContent = pct(current.risk_7d); renderRiskStatus(current.risk_7d);
    $("fault-chip").textContent = className(current.fault_type);
    $("fault-code").textContent = `${t("fault_code")}: ${String(current.fault_type || "healthy").toUpperCase()}`;
    $("explanation-ru").textContent = current.explanation_ru || "";
    $("explanation-kk").textContent = current.explanation_kk || "";
    $("detail-equipment-icon").className = `equipment-illustration ${equipmentKind(current.asset_type)}`;
    $("detail-equipment-icon").innerHTML = equipmentIcon(current.asset_type, true);
    renderRows(); renderCharts(data);
  }
  async function selectAsset(id, navigate = false, animate = true) {
    if (!id || !state.date) return;
    if (navigate) showTab("device");
    cancelPendingPrediction(false);
    state.asset = id;
    state.detail = null;
    destroyCharts();
    $("detail-body").hidden = true;
    const animated = animate && (navigate || state.activeTab === "device");
    const duration = AI_CALC_MIN_MS + Math.floor(Math.random() * (AI_CALC_MAX_MS - AI_CALC_MIN_MS + 1));
    const selection = { id, animated, duration, startedAt: performance.now(), frame: null, delayTimer: null, releaseDelay: null, controller: new AbortController(), ratio: 0 };
    activePrediction = selection;
    if (animated) {
      $("empty").hidden = true;
      $("ai-calculation").hidden = false;
      $("ai-calculation").setAttribute("aria-busy", "true");
      paintAiProgress(selection, 0);
      selection.minimumDelay = new Promise((resolve) => {
        selection.releaseDelay = resolve;
        selection.delayTimer = window.setTimeout(() => { selection.delayTimer = null; selection.releaseDelay = null; resolve(); }, duration);
      });
      selection.frame = requestAnimationFrame((time) => animateAiProgress(selection, time));
    } else {
      $("ai-calculation").hidden = true;
      $("empty").hidden = false; $("empty").textContent = t("loading");
    }
    renderRows();
    try {
      const request = api(`/api/assets/${encodeURIComponent(id)}?date=${encodeURIComponent(state.date)}`, { signal: selection.controller.signal });
      const data = animated ? (await Promise.all([request, selection.minimumDelay]))[0] : await request;
      if (activePrediction !== selection || state.asset !== id || (animated && state.activeTab !== "device")) return;
      if (!finishPrediction(selection)) return;
      renderDetail(data);
    } catch (error) {
      if (activePrediction !== selection || error?.name === "AbortError") return;
      finishPrediction(selection);
      state.detail = null; $("asset-title").textContent = id; $("detail-body").hidden = true; $("empty").hidden = false; $("empty").innerHTML = retryMarkup("detail", error, id);
    }
  }
  async function refreshRanking() {
    if (!state.date) return;
    $("rows").innerHTML = `<div class="loading-state"><span class="spinner"></span>${esc(t("loading"))}</div>`;
    try {
      const data = await api(`/api/ranking?date=${encodeURIComponent(state.date)}&limit=10`);
      state.items = data.items || []; renderKpis(); populateFilters(); renderRows();
      $("n-assets").textContent = new Intl.NumberFormat(locale()).format(Number(data.asset_count || 0));
      if (state.items.length) {
        const preferred = state.items.some((item) => item.asset_id === state.asset) ? state.asset : state.items[0].asset_id;
        await selectAsset(preferred, false, false);
      } else {
        state.asset = ""; state.detail = null; $("detail-body").hidden = true; $("empty").hidden = false; $("empty").textContent = t("empty_detail");
      }
    } catch (error) { $("rows").innerHTML = ""; $("ranking-empty").hidden = false; $("ranking-empty").innerHTML = retryMarkup("ranking", error); }
  }
  const repairMarker = { id: "repairMarker", afterDatasetsDraw(chart, _args, options) {
    if (!options?.indices?.length) return;
    const x = chart.scales.x; const area = chart.chartArea; const ctx = chart.ctx;
    ctx.save(); ctx.strokeStyle = "#C28F00"; ctx.fillStyle = "#704F00"; ctx.setLineDash([4, 4]); ctx.font = "600 10px Segoe UI, sans-serif";
    options.indices.forEach((index) => { const px = x.getPixelForValue(index); if (px < area.left || px > area.right) return; ctx.beginPath(); ctx.moveTo(px, area.top); ctx.lineTo(px, area.bottom); ctx.stroke(); ctx.fillText(t("repair"), Math.min(px + 4, area.right - 56), area.top + 12); });
    ctx.restore();
  } };
  function destroyCharts() { state.charts.forEach((chart) => chart.destroy()); state.shapChart?.destroy(); state.charts = []; state.shapChart = null; }
  function renderSensorCharts(history) {
    if (!window.Chart || !history.length) return;
    const series = [
      { id: "temperature-chart", key: "temperature_c", expected: "temperature_expected", color: "#900C3F", digits: 1 },
      { id: "vibration-chart", key: "vibration", expected: "vibration_expected", color: "#FF5733", digits: 2 },
      { id: "current-chart", key: "current_a", expected: "current_expected", color: "#C28F00", digits: 2 }
    ];
    const dates = history.map((point) => point.date); const repairs = history.map((point, index) => point.repair_event ? index : -1).filter((index) => index >= 0);
    series.forEach((item) => {
      const canvas = $(item.id); if (!canvas) return;
      state.charts.push(new Chart(canvas, { type: "line", data: { labels: dates, datasets: [
        { label: t("actual"), data: history.map((point) => point[item.key]), borderColor: item.color, backgroundColor: `${item.color}16`, pointRadius: 1.6, pointHoverRadius: 4, borderWidth: 2, tension: .3, fill: true, spanGaps: false },
        { label: t("normal_line"), data: history.map((point) => point[item.expected]), borderColor: `${item.color}99`, backgroundColor: "transparent", pointRadius: 0, borderWidth: 1.3, borderDash: [5, 4], tension: .3, fill: false, spanGaps: false }
      ] }, options: {
        responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { display: false }, repairMarker: { indices: repairs }, tooltip: { backgroundColor: "#0F172A", titleColor: "#F8FAFC", bodyColor: "#E2E8F0", borderColor: "#334155", borderWidth: 1, padding: 9, callbacks: { label: (context) => `${context.dataset.label}: ${context.parsed.y == null ? "—" : number(context.parsed.y, item.digits)}` } } },
        scales: { x: { grid: { color: "#E2E8F0" }, border: { display: false }, ticks: { color: "#64748B", maxTicksLimit: 7, maxRotation: 0, font: { size: 9 }, callback: (value) => { const date = String(dates[value] || ""); return date.slice(5).replace("-", "."); } } }, y: { grid: { color: "#E2E8F0" }, border: { display: false }, ticks: { color: "#64748B", maxTicksLimit: 4, font: { size: 9 }, callback: (value) => number(value, item.digits) } } }
      }, plugins: [repairMarker] }));
    });
  }
  function renderShapChart(factors) {
    const canvas = $("shap-chart"); const empty = $("no-shap"); const values = factors || [];
    state.shapChart?.destroy(); state.shapChart = null;
    if (!values.length) { canvas.hidden = true; empty.hidden = false; empty.textContent = t("no_shap"); return; }
    canvas.hidden = false; empty.hidden = true;
    state.shapChart = new Chart(canvas, { type: "bar", data: { labels: values.map((item) => state.lang === "ru" ? item.feature_label_ru : item.feature_label_kk), datasets: [{ label: t("shap_axis"), data: values.map((item) => Number(item.risk_contribution) * 100), backgroundColor: values.map((item) => Number(item.risk_contribution) >= 0 ? "#C70039" : "#FFC300"), borderColor: values.map((item) => Number(item.risk_contribution) >= 0 ? "#900C3F" : "#A87600"), borderWidth: 1, borderRadius: 6, borderSkipped: false, maxBarThickness: 24 }] }, options: {
      indexAxis: "y", responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { backgroundColor: "#0F172A", titleColor: "#F8FAFC", bodyColor: "#E2E8F0", borderColor: "#334155", borderWidth: 1, padding: 10, callbacks: { label: (context) => `${context.parsed.x >= 0 ? t("raised") : t("lowered")}: ${number(context.parsed.x, 3)} ${t("shap_unit")}` } } },
      scales: { x: { title: { display: true, text: t("shap_axis"), color: "#64748B" }, grid: { color: "#E2E8F0" }, border: { display: false }, ticks: { color: "#64748B", callback: (value) => number(value, 1) } }, y: { grid: { display: false }, border: { display: false }, ticks: { color: "#334155", font: { size: 10 } } } }
    } });
  }
  function renderCharts(data) {
    if (!data?.current) return; destroyCharts();
    const history = (data.history || []).slice(-state.days);
    const hasHistory = history.length > 0;
    $("sensor-series").hidden = !hasHistory; $("trend-legend").hidden = !hasHistory; $("no-history").hidden = hasHistory;
    if (hasHistory) renderSensorCharts(history); else $("no-history").textContent = t("no_history");
    renderShapChart(data.current.shap || []);
  }
  async function init() {
    try {
      const health = await api("/api/health");
      state.ready = health.status === "ok" && health.models_loaded && health.cache_loaded && health.data_loaded && health.shap_loaded;
      applyLanguage();
      if (!state.ready) throw new Error("demo cache is not ready");
      const meta = await api("/api/meta"); state.meta = meta;
      const availableDates = (meta.dates || []).filter((value) => /^\d{4}-\d{2}-\d{2}$/.test(String(value))).sort();
      state.date = availableDates.at(-1) || "";
      const firstDate = availableDates[0] || ""; const latestDate = availableDates.at(-1) || "";
      $("date").min = firstDate; $("date").max = latestDate; $("date").value = state.date;
      $("forecast-date").min = firstDate; $("forecast-date").max = latestDate; $("forecast-date").value = state.date;
      populateAssetSelect(); await Promise.all([refreshRanking(), refreshForecasts()]);
    } catch (error) {
      state.ready = false; applyLanguage(); $("rows").innerHTML = ""; $("ranking-empty").hidden = false;
      const message = String(error?.message || "");
      const reason = message.startsWith("HTTP ") ? `${t("forecast_error_status")} ${message}` : t("model_load_error");
      $("ranking-empty").textContent = reason;
      $("forecast-types").innerHTML = retryMarkup("init", reason);
    }
  }
  async function changeForecastDate(value) {
    if (!value || value === state.date) return;
    state.date = value; $("date").value = value; $("forecast-date").value = value;
    state.asset = ""; state.detail = null;
    await Promise.all([refreshRanking(), refreshForecasts()]);
  }
  $("date").addEventListener("change", (event) => changeForecastDate(event.target.value));
  $("forecast-date").addEventListener("change", (event) => changeForecastDate(event.target.value));
  $("forecast-types").addEventListener("click", (event) => {
    const card = event.target.closest("[data-forecast-type]");
    if (!card) return;
    state.selectedType = card.dataset.forecastType; renderForecasts();
  });
  $("forecast-back").addEventListener("click", () => { state.selectedType = ""; renderForecasts(); });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-retry]");
    if (!button) return;
    const action = button.dataset.retry;
    if (action === "forecasts") refreshForecasts();
    else if (action === "ranking") refreshRanking();
    else if (action === "detail") selectAsset(button.dataset.asset || state.asset, false);
        else if (action === "init") init();
  });
  $("forecast-assets").addEventListener("click", (event) => {
    const button = event.target.closest("[data-open-asset]");
    if (button) selectAsset(button.dataset.openAsset, true);
  });
  $("shop-filter").addEventListener("change", applyFilters); $("type-filter").addEventListener("change", applyFilters);
  $("clear-filters").addEventListener("click", () => { $("shop-filter").value = ""; $("type-filter").value = ""; applyFilters(); });
  $("asset-select").addEventListener("change", (event) => selectAsset(event.target.value, true));
  const drawer = $("nav-drawer"); const edge = $("nav-edge"); let drawerPinned = false; let drawerCloseTimer = null;
  function setDrawer(open, pin = null) {
    window.clearTimeout(drawerCloseTimer);
    if (pin !== null) drawerPinned = pin;
    drawer.classList.toggle("is-open", open); drawer.classList.toggle("is-pinned", drawerPinned);
    edge.setAttribute("aria-expanded", String(open)); edge.setAttribute("aria-label", t(open ? "close_menu" : "open_menu"));
    edge.querySelector("span").textContent = open ? "‹" : "›";
  }
  function deferDrawerClose() {
    window.clearTimeout(drawerCloseTimer);
    drawerCloseTimer = window.setTimeout(() => {
      if (!drawerPinned && !drawer.matches(":focus-within") && !drawer.matches(":hover")) setDrawer(false);
    }, 420);
  }
  drawer.addEventListener("pointerenter", () => setDrawer(true));
  drawer.addEventListener("pointerleave", deferDrawerClose);
  drawer.addEventListener("focusin", () => setDrawer(true));
  drawer.addEventListener("focusout", (event) => { if (!drawer.contains(event.relatedTarget)) deferDrawerClose(); });
  edge.addEventListener("pointerenter", () => setDrawer(true));
  edge.addEventListener("pointerleave", deferDrawerClose);
  edge.addEventListener("click", () => setDrawer(!drawerPinned, !drawerPinned));
  drawer.querySelectorAll("[data-tab]").forEach((button) => button.addEventListener("click", () => {
    showTab(button.dataset.tab);
    if (button.dataset.tab === "device" && state.asset && !state.detail && !activePrediction) selectAsset(state.asset, false);
    if (window.matchMedia("(hover: none)").matches) { button.blur(); setDrawer(false, false); }
  }));
  drawer.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); setDrawer(false, false); edge.focus(); return; }
    const items = [...drawer.querySelectorAll(".nav-item")]; const current = items.indexOf(document.activeElement);
    const next = event.key === "ArrowDown" ? (current + 1 + items.length) % items.length : event.key === "ArrowUp" ? (current - 1 + items.length) % items.length : event.key === "Home" ? 0 : event.key === "End" ? items.length - 1 : -1;
    if (next >= 0) { event.preventDefault(); items[next].focus(); }
  });
  document.querySelectorAll("[data-days]").forEach((button) => button.addEventListener("click", () => { state.days = Number(button.dataset.days); document.querySelectorAll("[data-days]").forEach((item) => item.classList.toggle("active", item === button)); if (state.detail) renderCharts(state.detail); }));
  $("lang-ru").addEventListener("click", () => { state.lang = "ru"; localStorage.setItem("pm-lang", "ru"); applyLanguage(); });
  $("lang-kk").addEventListener("click", () => { state.lang = "kk"; localStorage.setItem("pm-lang", "kk"); applyLanguage(); });
  applyLanguage(); init();
})();
