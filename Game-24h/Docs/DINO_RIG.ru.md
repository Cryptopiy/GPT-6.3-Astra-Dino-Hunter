> Архивная заметка. Машинный перевод для чтения. Сверяйте термины и команды с [оригиналом](DINO_RIG.md).

# Контракт с буровой установкой динозавров (одинаков для всех семи видов))

Пространство: метры, X вперед, Y слева, Z вверх, происхождение на земле под тазобедренными суставами. Связанная поза: нейтральная стоячая поза бокового ориентира, левая и правая симметрия,
Плоская нога на Z = 0. **Каждая кость имеет ротацию идентичности в позе связывания** (оси = оси тела), различаются только положения. Так что компонент пространства вращения кости IS его изменение от позы связывания.

Кости (родители до детей; количество может отличаться по видам, имена могут не совпадать)):
```
root (0,0,0)
 hips                                   centre between the hip joints
  spine_01 .. spine_04                  from the hips forward, spine_04 = chest over the shoulders
   neck_01 .. neck_0N                   N = 3 (Triceratops) .. 6 (Gallimimus)
    head                                joint at the back of the skull
     jaw, eye_l, eye_r, lid_l, lid_r    lid = upper eyelid, rotates about Y to close
   throat                               soft part under the neck (breathing, calls)
   shoulder_l/r > upperarm_l/r > lowerarm_l/r > hand_l/r > finger_l/r      walking fore feet: hand = metacarpus from the wrist, finger = the toe group
                                        theropod hands: finger_l/r plus finger2_l/r (and finger3 for Deinonychus, Gallimimus)
  belly                                 soft part, breathing and sway
  tail_01 .. tail_10
  thigh_l/r > shin_l/r > foot_l/r > toes_l/r     thigh = hip joint, shin = knee, foot = ankle, toes = ball of the foot
                                        Deinonychus also sickle_l/r (child of foot)
```
`Source_Assets/dinos/<species>/rig.json`:
```
{"species":"Triceratops","mass_kg":7500,
 "bones":[{"name":"root","parent":-1,"pos":[0,0,0],"quat":[1,0,0,0]}, ...],
 "markers":{"snout":[x,y,z],"mouth":[..],"tail_tip":[..],"toetip_l":[..],"toetip_r":[..],"fingertip_l":[..],"fingertip_r":[..],"heel_l":[..],"nostril":[..],
            "horn tips etc":[..]},
 "marker_bones":{"snout":"head","mouth":"jaw", ...}}
```
Файлы на виды в `Source_Assets/dinos/<species>/`: `rig.json`, `body.dmesh` (Скинированные игровые сетки, материальные слоты Body, Head, Eye, Horn/Claw, Рот, перья по мере необходимости, текстуры `T_<Species>_<Slot>_{C,N,ORM,H}.png`,
`organs.json` (сердце, легкие, мозг, позвоночник, большие артерии, кости как ellipsoids/capsules: название кости, центр, оси в метрах в связующем пространстве), `physics.json` (трупы тряпичных кукол).
Видовые названия папок: трицератопс, паразавролопус, трекс, деиноних, пахицефалозаврус, анкилозавр, галлимимус.
В нереальном: `/Game/Dinos/<Species>/SK_<Species>` и т.д. с видами, как в командной строке (`Triceratops`, `TRex`, ...).
