# Формат JSON-команд

Импорт принимает одну команду в UTF-8. Обязательное поле **action** задаёт действие. Неизвестные и повторяющиеся поля отклоняются. **parameters** содержит параметры действия. Действия над существующими объектами используют точное имя из текущей сцены.

| Действие | Поля верхнего уровня помимо action | Разрешённые параметры |
| --- | --- | --- |
| create_object | object_type, необязательное name | dimensions, location, rotation, detail и параметры материала |
| modify_object | name | new_name, dimensions, location, rotation. Требуется хотя бы один параметр |
| delete_object | name | — |
| assign_material | name | Параметры материала |
| create_light | — | preset. По умолчанию studio |
| create_camera | — | target. По умолчанию кадрирует сцену |
| generate_scene | — | template, seed. По умолчанию room и 0 |
| inspect_scene | — | Без параметров. Показывает сводку в Blender |

Типы объектов: **cube**, **sphere**, **cylinder**, **cone**, **plane**, **torus**, **table**, **chair**, **cabinet**, **building**, **tree**.

**dimensions** и **location** принимают тройки чисел в единицах Blender. При создании dimensions задаёт локальные габариты меша до поворота. Для plane используется X и Y. Поле **rotation** задаёт углы XYZ в градусах. Поле **detail** принимает целое число от 6 до 64. Имена ограничены 63 байтами UTF-8.

Материалы: **metal**, **wood**, **glass**, **plastic**, **stone**, **concrete**, **emission**. Параметры материала включают **material** (по умолчанию plastic), **color** (четыре компоненты RGBA в линейном пространстве от 0 до 1), **roughness**, **metallic** (оба от 0 до 1), **ior** (от 1 до 3) и **strength** (от 0 до 100 для свечения).

Пресеты света: **studio**, **day**, **night**, **cinematic**, **emergency**. Шаблоны: **room**, **lab**, **forest**, **solar**. Seed допускает знаковые 32-битные целые числа.

После импорта modify_object, delete_object и assign_material Blender открывает диалог подтверждения. Для получения полного снимка сцены используйте кнопку **Экспортировать описание сцены** в инспекторе.
