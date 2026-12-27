"""All texts of the interface -> Content/Data/strings.json  {"key": ["русский", "English"]}.  python Scripts/ui/make_strings.py"""
import json
from pathlib import Path
S = {
# menu
"menu.hunt": ("Охота", "Hunt"), "menu.continue": ("Продолжить охоту", "Continue the hunt"), "menu.settings": ("Настройки", "Settings"), "menu.controls": ("Управление", "Controls"), "menu.quit": ("Выход", "Quit"),
"menu.journal": ("Журнал", "Journal"), "menu.resume": ("Продолжить", "Resume"), "menu.totitle": ("Выйти в меню", "Leave to menu"), "menu.todesktop": ("Выйти из игры", "Quit the game"), "menu.back": ("Назад", "Back"),
"menu.pause": ("Привал", "Paused"), "menu.trophies": ("Добыто {0} из 7", "{0} of 7 taken"),
"menu.sub": ("Горный заповедник, северный берег озера", "Mountain reserve, north shore of the lake"),
# settings
"set.quality": ("Качество графики", "Graphics quality"), "set.q0": ("низкое", "low"), "set.q1": ("среднее", "medium"), "set.q2": ("высокое", "high"), "set.q3": ("наилучшее", "best"),
"set.scale": ("Чёткость изображения", "Render resolution"), "set.window": ("Режим экрана", "Display mode"), "set.full": ("весь экран", "full screen"), "set.wind": ("окно", "window"),
"set.volume": ("Громкость", "Volume"), "set.sens": ("Чувствительность мыши", "Mouse sensitivity"), "set.sens2": ("Чувствительность в прицеле", "Sensitivity in the scope"), "set.invert": ("Инверсия по вертикали", "Inverted look"),
"set.bullet": ("Камера за пулей", "Bullet camera"), "set.hints": ("Подсказки по клавишам", "Key hints"), "set.ammo": ("Показывать патроны", "Cartridge count"), "set.lang": ("Язык", "Language"), "set.russian": ("русский", "Russian"), "set.english": ("английский", "English"),
"on": ("да", "on"), "off": ("нет", "off"),
# controls
"key.move": ("Идти", "Walk"), "key.look": ("Смотреть", "Look"), "key.sprint": ("Бежать", "Sprint"), "key.breath": ("Задержать дыхание в прицеле", "Hold breath while aiming"), "key.jog": ("Лёгкий бег", "Jog"),
"key.crouch": ("Пригнуться", "Crouch"), "key.prone": ("Лечь", "Lie down"), "key.step": ("Перешагнуть, взобраться", "Step over, climb"), "key.aim": ("Прицелиться", "Aim"), "key.fire": ("Выстрелить", "Fire"), "key.bolt": ("Отпустить: передёрнуть затвор", "Release: work the bolt"),
"key.load": ("Зарядить один патрон", "Load one cartridge"), "key.zoom": ("Кратность прицела", "Scope magnification"), "key.inspect": ("Осмотреть винтовку", "Look over the rifle"), "key.examine": ("Осмотреть след, кровь, зверя", "Examine track, blood, animal"),
"key.wind": ("Проверить ветер", "Test the wind"), "key.journal": ("Журнал", "Journal"), "key.menu": ("Меню", "Menu"), "key.hints": ("Подсказка по клавишам", "Key hints"),
"k.mouse": ("мышь", "mouse"), "k.lmb": ("ЛКМ", "LMB"), "k.rmb": ("ПКМ", "RMB"), "k.wheel": ("колесо", "wheel"), "k.space": ("пробел", "space"),
"ctl.walk": ("Движение", "Movement"), "ctl.rifle": ("Винтовка", "Rifle"), "ctl.sense": ("Охота", "Hunting"),
"ctl.tip1": ("Ветер несёт ваш запах. Подходите против ветра.", "The wind carries your scent. Approach against it."),
"ctl.tip2": ("Шаг по мху почти не слышен, бег по гравию слышно издалека.", "Walking on moss is quiet, running on gravel is heard far away."),
"ctl.tip3": ("Удерживайте кнопку после выстрела, чтобы видеть попадание.", "Hold the button after the shot to see the hit."),
# hints
"hint.move": ("Идти", "Walk"), "hint.crouch": ("Пригнуться, тише и незаметнее", "Crouch: quieter, harder to see"), "hint.aim": ("Прицелиться", "Aim"), "hint.breath": ("Задержать дыхание", "Hold your breath"),
"hint.bolt": ("Отпустите кнопку, чтобы передёрнуть затвор", "Release the button to work the bolt"), "hint.load": ("Зарядить патрон", "Load a cartridge"), "hint.wind": ("Проверить ветер", "Test the wind"), "hint.track": ("Осмотреть след", "Examine the track"),
"hint.journal": ("Открыть журнал", "Open the journal"), "hint.rest": ("Отдохнуть у костра", "Rest by the fire"),
# prompts
"do.track": ("Осмотреть след", "Examine the track"), "do.blood": ("Осмотреть кровь", "Examine the blood"), "do.animal": ("Осмотреть добычу", "Examine the animal"), "do.journal": ("Открыть журнал", "Open the journal"), "do.fire": ("Отдохнуть у костра", "Rest by the fire"),
# opening
"open.1": ("Долина пуста только на первый взгляд.", "The valley only looks empty."), "open.2": ("Семь видов. По одному трофею каждого.", "Seven species. One trophy of each."), "open.3": ("Журнал лежит на столе.", "The journal is on the table."),
"wake.1": ("Утро. Вы очнулись в лагере.", "Morning. You wake up in the camp."),
# wind
"wind.0": ("штиль", "calm"), "wind.1": ("слабый ветер", "light wind"), "wind.2": ("умеренный ветер", "moderate wind"), "wind.3": ("сильный ветер", "strong wind"), "wind.ms": ("{0} м/с", "{0} m/s"),
# tracks and blood
"tr.who": ("След: {0}", "Track: {0}"), "tr.fresh": ("совсем свежий", "very fresh"), "tr.min": ("ему {0}", "{0} old"), "tr.old": ("старый, края осыпались", "old, the edges have crumbled"),
"tr.stand": ("стоял на месте", "was standing"), "tr.walk": ("шёл шагом", "was walking"), "tr.trot": ("шёл рысью", "was trotting"), "tr.run": ("бежал", "was running"), "tr.dir": ("ведёт {0}", "leads {0}"), "tr.size": ("длина {0} см", "{0} cm long"), "tr.you": ("Это ваш собственный след", "This is your own track"),
"bl.head": ("Кровь", "Blood"), "bl.froth": ("Розовая, с пеной: задето лёгкое. Далеко не уйдёт", "Pink and frothy: a lung is hit. It will not go far"), "bl.much": ("Тёмная и обильная: рана тяжёлая", "Dark and plentiful: a heavy wound"), "bl.little": ("Редкие капли: рана лёгкая", "A few drops: a light wound"), "bl.fresh": ("ещё не подсохла", "not dry yet"), "bl.dry": ("подсохла", "drying"), "bl.old": ("засохла", "dry"),
# trophy view
"tv.title": ("Путь пули", "Path of the bullet"), "tv.shot": ("Выстрел {0} из {1}", "Shot {0} of {1}"), "tv.dist": ("Дистанция", "Distance"), "tv.flight": ("Полёт пули", "Time of flight"), "tv.energy": ("Энергия удара", "Impact energy"), "tv.depth": ("Глубина", "Penetration"), "tv.hit": ("Задето", "Hit"), "tv.exit": ("Навылет", "Passed through"), "tv.inside": ("Осталась в теле", "Stayed inside"), "tv.defl": ("Рикошет от брони", "Deflected by armour"), "tv.next": ("Следующий выстрел", "Next shot"), "tv.write": ("Записать в журнал", "Write in the journal"), "tv.done": ("Закрыть", "Close"),
"org.Skin": ("кожа", "skin"), "org.Muscle": ("мышцы", "muscle"), "org.Bone": ("кость", "bone"), "org.Armour": ("броня", "armour"), "org.Brain": ("мозг", "brain"), "org.Spine": ("позвоночник", "spine"), "org.Heart": ("сердце", "heart"), "org.Lung": ("лёгкие", "lungs"), "org.Liver": ("печень", "liver"), "org.Gut": ("брюхо", "gut"), "org.Artery": ("артерия", "artery"), "org.Leg": ("нога", "leg"), "org.None": ("мягкие ткани", "soft tissue"),
# journal
"j.title": ("Охотничий журнал", "Hunting journal"), "j.seven": ("Семь видов долины", "Seven species of the valley"), "j.count": ("Добыто {0} из 7", "{0} of 7 taken"), "j.all": ("Все семь. Журнал закончен.", "All seven. The journal is complete."), "j.taken": ("видов добыто", "species taken"), "j.none": ("Страницы пока пусты.", "The pages are still empty."),
"j.weight": ("Вес", "Weight"), "j.length": ("Длина", "Length"), "j.who": ("Зверь", "Animal"), "j.dist": ("Дистанция", "Distance"), "j.shots": ("Выстрелов", "Shots"), "j.place": ("Место", "Place"), "j.time": ("Время", "Time"), "j.score": ("Оценка трофея", "Trophy score"), "j.track": ("След", "Track"),
"j.hint": ("листать", "turn pages"), "j.close": ("закрыть", "close"),
"u.kg": ("{0} кг", "{0} kg"), "u.m": ("{0} м", "{0} m"), "u.cm": ("{0} см", "{0} cm"), "u.s": ("{0} с", "{0} s"), "u.kj": ("{0} кДж", "{0} kJ"),
"sex.m": ("самец", "male"), "sex.f": ("самка", "female"), "age.calf": ("детёныш", "calf"), "age.young.m": ("молодой", "young"), "age.young.f": ("молодая", "young"), "age.adult.m": ("взрослый", "adult"), "age.adult.f": ("взрослая", "adult"), "age.old.m": ("старый", "old"), "age.old.f": ("старая", "old"),
"coat.1": ("тёмный окрас", "dark coat"), "coat.2": ("светлый окрас", "pale coat"), "coat.3": ("редкий окрас", "rare coat"),
"why.big": ("очень крупный", "very large"), "why.small": ("некрупный", "small"), "why.calf": ("ещё не вырос", "not yet grown"), "why.old": ("старый, матёрый", "old and seasoned"), "why.rare": ("редкий окрас", "rare coat"), "why.clean": ("чистый выстрел", "a clean shot"), "why.heart": ("точно в сердце", "right in the heart"), "why.many": ("много ран", "many wounds"), "why.far": ("дальний выстрел", "a long shot"), "why.plain": ("обычный зверь", "an ordinary animal"),
"grade.0": ("скромный трофей", "a modest trophy"), "grade.1": ("хороший трофей", "a good trophy"), "grade.2": ("отличный трофей", "an excellent trophy"), "grade.3": ("выдающийся трофей", "an outstanding trophy"),
"season.0": ("весна", "spring"), "season.1": ("лето", "summer"), "season.2": ("осень", "autumn"), "season.3": ("зима", "winter"),
"place.Lake": ("Озеро", "Lake"), "place.River": ("Река", "River"), "place.OldForest": ("Старый лес", "Old forest"), "place.AspenSlope": ("Осиновый склон", "Aspen slope"), "place.Meadow": ("Луга", "Meadows"), "place.Camp": ("У лагеря", "Near the camp"), "place.Ledges": ("Скальные уступы", "Rocky ledges"), "place.None": ("Долина", "The valley"),
# rest
"rest.title": ("Отдых у костра", "Rest by the fire"), "rest.hour": ("Час", "Hour"), "rest.weather": ("Погода", "Weather"), "rest.season": ("Время года", "Season"), "rest.go": ("Отдыхать", "Rest"), "rest.now": ("Сейчас {0}, {1}, {2}", "Now {0}, {1}, {2}"),
"rest.keep": ("как сейчас", "as it is"),
"weather.0": ("ясно", "clear"), "weather.1": ("туман", "fog"), "weather.2": ("дождь", "rain"), "weather.3": ("гроза", "storm"), "weather.4": ("снегопад", "snowfall"),
"load.1": ("Тираннозавр охотится ночью и находит добычу по запаху крови.", "The Tyrannosaurus hunts at night and finds prey by the smell of blood."),
"load.2": ("Галлимимы видят далеко. Держитесь ниже травы.", "Gallimimus see far. Stay below the grass."),
"load.3": ("Трицератопс разворачивается к опасности лицом. Дерево между вами спасает.", "A Triceratops turns to face danger. A tree between you will save you."),
"load.4": ("Паразауролофы слышат шаги раньше, чем вы увидите стадо.", "Parasaurolophus hear steps before you see the herd."),
"load.5": ("Броня анкилозавра держит пулю. Ищите мягкое место.", "The armour of an Ankylosaurus stops a bullet. Look for a soft spot."),
"load.wait": ("Рассвет над озером", "Dawn over the lake"),
"dir.0": ("на север", "north"), "dir.1": ("на северо-восток", "north-east"), "dir.2": ("на восток", "east"), "dir.3": ("на юго-восток", "south-east"), "dir.4": ("на юг", "south"), "dir.5": ("на юго-запад", "south-west"), "dir.6": ("на запад", "west"), "dir.7": ("на северо-запад", "north-west"),
}
SP = {
"Triceratops": ("Трицератопс", "Triceratops", "Triceratops horridus", "Река, брод. Ходит с четырёх до семи вечера.", "The river, the ford. Moves from four to seven in the evening.", "Чует слабо. Если заметил вблизи, бросается прямо. Встать за толстый ствол.", "Weak nose. If it sees you close by, it charges straight. Stand behind a thick trunk."),
"Parasaurolophus": ("Паразауролоф", "Parasaurolophus", "Parasaurolophus walkeri", "Озеро. На рассвете с пяти до восьми и вечером после шести.", "The lake. At dawn from five to eight and after six in the evening.", "Слышит всё. Встаёт на задние ноги, трубит, и стадо уходит.", "Hears everything. Rises on its hind legs, trumpets, and the herd is gone."),
"TRex": ("Тираннозавр", "Tyrannosaurus", "Tyrannosaurus rex", "Старый лес, ночью. Один на всю долину.", "The old forest, at night. The only one in the valley.", "Идёт на запах. Лес замолкает раньше, чем он появится.", "Follows the scent. The forest falls silent before it appears."),
"Deinonychus": ("Дейноних", "Deinonychus", "Deinonychus antirrhopus", "Лесные ручьи, рассвет и закат.", "Forest streams, dawn and dusk.", "Видит отлично. Замирает, потом обходит кругом. Оглядываться назад.", "Sees very well. Freezes, then circles round. Look behind you."),
"Pachycephalosaurus": ("Пахицефалозавр", "Pachycephalosaurus", "Pachycephalosaurus wyomingensis", "Осиновые склоны, утром до девяти и под вечер.", "Aspen slopes, before nine and towards evening.", "Замечает движение. Бежит вверх по склону и там оглядывается.", "Notices movement. Runs uphill and looks back from there."),
"Ankylosaurus": ("Анкилозавр", "Ankylosaurus", "Ankylosaurus magniventris", "Лесные склоны и уступы, днём.", "Forested slopes and ledges, by day.", "Броня держит пулю. Мягко под шеей и на брюхе. Беречься хвоста.", "The armour stops a bullet. Soft under the neck and belly. Mind the tail."),
"Gallimimus": ("Галлимим", "Gallimimus", "Gallimimus bullatus", "Луга и отмели, весь день.", "Meadows and gravel bars, all day.", "Зоркий. Стая срывается дугой и через пару сотен шагов оглядывается.", "Keen sight. The flock breaks away in an arc and looks back after a few hundred paces."),
}
for k, (ru, en, lat, hr, he, nr, ne) in SP.items():
    S[f"sp.{k}"] = (ru, en); S[f"sp.{k}.lat"] = (lat, lat); S[f"sp.{k}.where"] = (hr, he); S[f"sp.{k}.note"] = (nr, ne)
f = Path(__file__).resolve().parents[2] / "Content/Data/strings.json"
f.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(list(v), ensure_ascii=False)}" for k, v in S.items()) + "\n}\n", encoding="utf-8"); print(f, len(S))
