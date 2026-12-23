"""Curated starter catalog for the FitCoach exercise library.

All seeded exercises remain in draft status until a qualified reviewer checks
exercise identity, biomechanics, contraindications, cues, and media licensing.
This module is explicit: importing it or initializing the DB never seeds data.
"""
from fitcoach import db as database

MUSCLES = {
    "chest": ("سینه", "Chest", "upper"),
    "lats": ("پشتی بزرگ", "Latissimus dorsi", "back"),
    "upper_back": ("پشت میانی و بالایی", "Upper back", "back"),
    "rear_delts": ("سرشانه پشتی", "Rear deltoids", "shoulders"),
    "front_delts": ("سرشانه جلویی", "Front deltoids", "shoulders"),
    "side_delts": ("سرشانه میانی", "Lateral deltoids", "shoulders"),
    "triceps": ("پشت بازو", "Triceps", "arms"),
    "biceps": ("جلو بازو", "Biceps", "arms"),
    "forearms": ("ساعد", "Forearms", "arms"),
    "quadriceps": ("چهارسر ران", "Quadriceps", "legs"),
    "hamstrings": ("همسترینگ", "Hamstrings", "legs"),
    "glutes": ("سرینی", "Gluteal muscles", "legs"),
    "calves": ("ساق پا", "Calves", "legs"),
    "erectors": ("راست‌کننده‌های ستون فقرات", "Spinal erectors", "back"),
    "abs": ("عضلات شکم", "Abdominals", "core"),
    "obliques": ("عضلات مورب شکم", "Obliques", "core"),
    "adductors": ("نزدیک‌کننده‌های ران", "Hip adductors", "legs"),
    "abductors": ("دورکننده‌های ران", "Hip abductors", "legs"),
    "traps": ("ذوزنقه‌ای", "Trapezius", "back"),
    "full_body": ("تمام بدن", "Full body", "full_body"),
}

EQUIPMENT = {
    "barbell": ("هالتر", "Barbell"),
    "dumbbell": ("دمبل", "Dumbbell"),
    "machine": ("دستگاه", "Machine"),
    "cable": ("کابل", "Cable machine"),
    "bodyweight": ("وزن بدن", "Bodyweight"),
    "medicine_ball": ("توپ پزشکی", "Medicine ball"),
    "bench": ("نیمکت", "Bench"),
    "pullup_bar": ("میله بارفیکس", "Pull-up bar"),
    "smith_machine": ("دستگاه اسمیت", "Smith machine"),
    "kettlebell": ("کتل‌بل", "Kettlebell"),
    "resistance_band": ("کش مقاومتی", "Resistance band"),
    "box": ("باکس", "Plyometric box"),
    "ez_bar": ("میله EZ", "EZ bar"),
    "trap_bar": ("ترپ‌بار", "Trap bar"),
    "dip_bars": ("پارالل", "Dip bars"),
}

# slug, Persian name, English name, pattern, level, type, primary muscle,
# secondary muscle, equipment. The list intentionally contains no media URLs.
EXERCISES = [
    ("barbell-flat-bench-press","پرس سینه هالتر","Barbell Bench Press","horizontal_push","beginner","compound","chest","triceps","barbell"),
    ("barbell-incline-bench-press","پرس بالاسینه هالتر","Incline Barbell Bench Press","horizontal_push","intermediate","compound","chest","front_delts","barbell"),
    ("barbell-decline-bench-press","پرس زیرسینه هالتر","Decline Barbell Bench Press","horizontal_push","intermediate","compound","chest","triceps","barbell"),
    ("dumbbell-flat-bench-press","پرس سینه دمبل","Dumbbell Bench Press","horizontal_push","beginner","compound","chest","triceps","dumbbell"),
    ("dumbbell-incline-press","پرس بالاسینه دمبل","Incline Dumbbell Press","horizontal_push","beginner","compound","chest","front_delts","dumbbell"),
    ("dumbbell-decline-press","پرس زیرسینه دمبل","Decline Dumbbell Press","horizontal_push","intermediate","compound","chest","triceps","dumbbell"),
    ("machine-chest-press","پرس سینه دستگاه","Machine Chest Press","horizontal_push","beginner","compound","chest","triceps","machine"),
    ("smith-machine-bench-press","پرس سینه اسمیت","Smith Machine Bench Press","horizontal_push","beginner","compound","chest","triceps","smith_machine"),
    ("push-up","شنا سوئدی","Push-up","horizontal_push","beginner","compound","chest","triceps","bodyweight"),
    ("kneeling-push-up","شنا سوئدی زانو","Kneeling Push-up","horizontal_push","beginner","compound","chest","triceps","bodyweight"),
    ("weighted-push-up","شنا سوئدی وزنه‌دار","Weighted Push-up","horizontal_push","advanced","compound","chest","triceps","bodyweight"),
    ("parallel-bar-dip","دیپ پارالل","Parallel Bar Dip","vertical_push","intermediate","compound","triceps","chest","dip_bars"),
    ("dumbbell-chest-fly","فلای سینه دمبل","Dumbbell Chest Fly","isolation","beginner","isolation","chest","front_delts","dumbbell"),
    ("cable-chest-fly","فلای سینه کابل","Cable Chest Fly","isolation","beginner","isolation","chest","front_delts","cable"),
    ("low-to-high-cable-fly","فلای کابل از پایین به بالا","Low-to-High Cable Fly","isolation","intermediate","isolation","chest","front_delts","cable"),
    ("high-to-low-cable-fly","فلای کابل از بالا به پایین","High-to-Low Cable Fly","isolation","intermediate","isolation","chest","triceps","cable"),
    ("pec-deck-fly","فلای دستگاه پروانه","Pec Deck Fly","isolation","beginner","isolation","chest","front_delts","machine"),
    ("close-grip-bench-press","پرس سینه دست جمع","Close-Grip Bench Press","horizontal_push","intermediate","compound","triceps","chest","barbell"),
    ("barbell-bent-over-row","زیربغل هالتر خم","Barbell Bent-over Row","horizontal_pull","intermediate","compound","upper_back","lats","barbell"),
    ("pendlay-row","پارویی پندلی","Pendlay Row","horizontal_pull","advanced","compound","upper_back","erectors","barbell"),
    ("chest-supported-row","زیربغل دستگاه تکیه‌دار","Chest-Supported Row","horizontal_pull","beginner","compound","upper_back","lats","machine"),
    ("seated-cable-row","قایقی سیم‌کش","Seated Cable Row","horizontal_pull","beginner","compound","lats","upper_back","cable"),
    ("single-arm-dumbbell-row","زیربغل دمبل تک‌دست","Single-arm Dumbbell Row","horizontal_pull","beginner","compound","lats","biceps","dumbbell"),
    ("t-bar-row","تی‌بار رو","T-Bar Row","horizontal_pull","intermediate","compound","upper_back","lats","barbell"),
    ("inverted-row","پارویی معکوس","Inverted Row","horizontal_pull","beginner","compound","upper_back","biceps","bodyweight"),
    ("lat-pulldown-wide","لت سیم‌کش دست باز","Wide-Grip Lat Pulldown","vertical_pull","beginner","compound","lats","biceps","cable"),
    ("lat-pulldown-close","لت سیم‌کش دست جمع","Close-Grip Lat Pulldown","vertical_pull","beginner","compound","lats","biceps","cable"),
    ("pull-up","بارفیکس","Pull-up","vertical_pull","intermediate","compound","lats","biceps","pullup_bar"),
    ("chin-up","بارفیکس دست برعکس","Chin-up","vertical_pull","intermediate","compound","lats","biceps","pullup_bar"),
    ("assisted-pull-up","بارفیکس کمکی","Assisted Pull-up","vertical_pull","beginner","compound","lats","biceps","machine"),
    ("straight-arm-pulldown","پول‌اور سیم‌کش دست صاف","Straight-arm Cable Pulldown","isolation","beginner","isolation","lats","triceps","cable"),
    ("face-pull","فیس پول","Face Pull","horizontal_pull","beginner","isolation","rear_delts","upper_back","cable"),
    ("dumbbell-rear-delt-fly","نشر خم دمبل","Dumbbell Rear Delt Fly","isolation","beginner","isolation","rear_delts","upper_back","dumbbell"),
    ("back-extension","فیله کمر","Back Extension","hinge","beginner","compound","erectors","glutes","bodyweight"),
    ("barbell-overhead-press","پرس سرشانه هالتر","Barbell Overhead Press","vertical_push","intermediate","compound","front_delts","triceps","barbell"),
    ("seated-dumbbell-shoulder-press","پرس سرشانه دمبل نشسته","Seated Dumbbell Shoulder Press","vertical_push","beginner","compound","front_delts","side_delts","dumbbell"),
    ("machine-shoulder-press","پرس سرشانه دستگاه","Machine Shoulder Press","vertical_push","beginner","compound","front_delts","triceps","machine"),
    ("arnold-press","آرنولدی پرس","Arnold Press","vertical_push","intermediate","compound","front_delts","side_delts","dumbbell"),
    ("landmine-press","لندماین پرس","Landmine Press","vertical_push","intermediate","compound","front_delts","triceps","barbell"),
    ("dumbbell-lateral-raise","نشر جانب دمبل","Dumbbell Lateral Raise","isolation","beginner","isolation","side_delts","traps","dumbbell"),
    ("cable-lateral-raise","نشر جانب کابل","Cable Lateral Raise","isolation","beginner","isolation","side_delts","traps","cable"),
    ("dumbbell-front-raise","نشر جلو دمبل","Dumbbell Front Raise","isolation","beginner","isolation","front_delts","chest","dumbbell"),
    ("reverse-pec-deck","نشر معکوس دستگاه","Reverse Pec Deck","isolation","beginner","isolation","rear_delts","upper_back","machine"),
    ("barbell-upright-row","کول هالتر","Barbell Upright Row","isolation","intermediate","compound","traps","side_delts","barbell"),
    ("dumbbell-shrug","شراگ دمبل","Dumbbell Shrug","isolation","beginner","isolation","traps","forearms","dumbbell"),
    ("barbell-biceps-curl","جلو بازو هالتر","Barbell Biceps Curl","isolation","beginner","isolation","biceps","forearms","barbell"),
    ("ez-bar-curl","جلو بازو هالتر EZ","EZ-bar Curl","isolation","beginner","isolation","biceps","forearms","ez_bar"),
    ("alternating-dumbbell-curl","جلو بازو دمبل تناوبی","Alternating Dumbbell Curl","isolation","beginner","isolation","biceps","forearms","dumbbell"),
    ("incline-dumbbell-curl","جلو بازو دمبل روی میز شیب‌دار","Incline Dumbbell Curl","isolation","intermediate","isolation","biceps","forearms","dumbbell"),
    ("hammer-curl","جلو بازو چکشی","Hammer Curl","isolation","beginner","isolation","biceps","forearms","dumbbell"),
    ("preacher-curl","جلو بازو لاری","Preacher Curl","isolation","beginner","isolation","biceps","forearms","machine"),
    ("cable-biceps-curl","جلو بازو سیم‌کش","Cable Biceps Curl","isolation","beginner","isolation","biceps","forearms","cable"),
    ("concentration-curl","جلو بازو تمرکزی","Concentration Curl","isolation","beginner","isolation","biceps","forearms","dumbbell"),
    ("reverse-curl","جلو بازو معکوس","Reverse Curl","isolation","intermediate","isolation","forearms","biceps","ez_bar"),
    ("triceps-rope-pushdown","پشت بازو سیم‌کش طنابی","Rope Triceps Pushdown","isolation","beginner","isolation","triceps","forearms","cable"),
    ("triceps-straight-bar-pushdown","پشت بازو سیم‌کش میله صاف","Straight-bar Triceps Pushdown","isolation","beginner","isolation","triceps","forearms","cable"),
    ("overhead-cable-triceps-extension","پشت بازو سیم‌کش بالای سر","Overhead Cable Triceps Extension","isolation","beginner","isolation","triceps","front_delts","cable"),
    ("lying-ez-bar-triceps-extension","پشت بازو خوابیده EZ","Lying EZ-bar Triceps Extension","isolation","intermediate","isolation","triceps","front_delts","ez_bar"),
    ("dumbbell-overhead-triceps-extension","پشت بازو دمبل بالای سر","Dumbbell Overhead Triceps Extension","isolation","beginner","isolation","triceps","front_delts","dumbbell"),
    ("dumbbell-kickback","پشت بازو کیک‌بک دمبل","Dumbbell Triceps Kickback","isolation","beginner","isolation","triceps","front_delts","dumbbell"),
    ("barbell-back-squat","اسکوات هالتر از پشت","Barbell Back Squat","squat","intermediate","compound","quadriceps","glutes","barbell"),
    ("barbell-front-squat","اسکوات جلو هالتر","Barbell Front Squat","squat","advanced","compound","quadriceps","abs","barbell"),
    ("goblet-squat","گابلت اسکوات","Goblet Squat","squat","beginner","compound","quadriceps","glutes","dumbbell"),
    ("bodyweight-squat","اسکوات وزن بدن","Bodyweight Squat","squat","beginner","compound","quadriceps","glutes","bodyweight"),
    ("leg-press","پرس پا دستگاه","Leg Press","squat","beginner","compound","quadriceps","glutes","machine"),
    ("hack-squat","هاک اسکوات","Hack Squat","squat","intermediate","compound","quadriceps","glutes","machine"),
    ("smith-machine-squat","اسکوات اسمیت","Smith Machine Squat","squat","beginner","compound","quadriceps","glutes","smith_machine"),
    ("bulgarian-split-squat","اسپلیت اسکوات بلغاری","Bulgarian Split Squat","lunge","intermediate","compound","quadriceps","glutes","dumbbell"),
    ("reverse-lunge","لانج معکوس","Reverse Lunge","lunge","beginner","compound","glutes","quadriceps","bodyweight"),
    ("walking-lunge","لانج راه‌رفتنی","Walking Lunge","lunge","intermediate","compound","quadriceps","glutes","dumbbell"),
    ("step-up","استپ آپ","Step-up","lunge","beginner","compound","glutes","quadriceps","box"),
    ("leg-extension","جلو پا دستگاه","Leg Extension","isolation","beginner","isolation","quadriceps","—","machine"),
    ("seated-leg-curl","پشت پا نشسته دستگاه","Seated Leg Curl","isolation","beginner","isolation","hamstrings","calves","machine"),
    ("lying-leg-curl","پشت پا خوابیده دستگاه","Lying Leg Curl","isolation","beginner","isolation","hamstrings","calves","machine"),
    ("romanian-deadlift","ددلیفت رومانیایی","Romanian Deadlift","hinge","intermediate","compound","hamstrings","glutes","barbell"),
    ("dumbbell-romanian-deadlift","ددلیفت رومانیایی دمبل","Dumbbell Romanian Deadlift","hinge","beginner","compound","hamstrings","glutes","dumbbell"),
    ("conventional-deadlift","ددلیفت کلاسیک","Conventional Deadlift","hinge","advanced","compound","glutes","erectors","barbell"),
    ("sumo-deadlift","ددلیفت سومو","Sumo Deadlift","hinge","intermediate","compound","glutes","adductors","barbell"),
    ("trap-bar-deadlift","ددلیفت ترپ‌بار","Trap-bar Deadlift","hinge","intermediate","compound","quadriceps","glutes","trap_bar"),
    ("barbell-hip-thrust","هیپ تراست هالتر","Barbell Hip Thrust","hinge","beginner","compound","glutes","hamstrings","barbell"),
    ("glute-bridge","پل باسن","Glute Bridge","hinge","beginner","compound","glutes","abs","bodyweight"),
    ("cable-glute-kickback","کیک‌بک باسن کابل","Cable Glute Kickback","isolation","beginner","isolation","glutes","hamstrings","cable"),
    ("hip-abduction-machine","دستگاه خارج ران","Hip Abduction Machine","isolation","beginner","isolation","abductors","glutes","machine"),
    ("hip-adduction-machine","دستگاه داخل ران","Hip Adduction Machine","isolation","beginner","isolation","adductors","quadriceps","machine"),
    ("standing-calf-raise","ساق پا ایستاده","Standing Calf Raise","isolation","beginner","isolation","calves","—","machine"),
    ("seated-calf-raise","ساق پا نشسته","Seated Calf Raise","isolation","beginner","isolation","calves","—","machine"),
    ("donkey-calf-raise","ساق پا دانکی","Donkey Calf Raise","isolation","intermediate","isolation","calves","—","machine"),
    ("plank","پلانک","Plank","core","beginner","isometric","abs","obliques","bodyweight"),
    ("side-plank","پلانک بغل","Side Plank","core","beginner","isometric","obliques","abs","bodyweight"),
    ("dead-bug","ددباگ","Dead Bug","core","beginner","control","abs","obliques","bodyweight"),
    ("bird-dog","برد داگ","Bird Dog","core","beginner","control","abs","erectors","bodyweight"),
    ("crunch","کرانچ","Crunch","core","beginner","isolation","abs","—","bodyweight"),
    ("reverse-crunch","کرانچ معکوس","Reverse Crunch","core","beginner","isolation","abs","—","bodyweight"),
    ("cable-crunch","کرانچ سیم‌کش","Cable Crunch","core","intermediate","isolation","abs","—","cable"),
    ("hanging-knee-raise","بالا آوردن زانو از بارفیکس","Hanging Knee Raise","core","intermediate","compound","abs","forearms","pullup_bar"),
    ("hanging-leg-raise","بالا آوردن پا از بارفیکس","Hanging Leg Raise","core","advanced","compound","abs","forearms","pullup_bar"),
    ("pallof-press","پالوف پرس","Pallof Press","core","beginner","isometric","obliques","abs","cable"),
    ("russian-twist","چرخش روسی","Russian Twist","core","intermediate","compound","obliques","abs","bodyweight"),
    ("farmer-carry","فارمر کری","Farmer Carry","carry","intermediate","carry","forearms","traps","dumbbell"),
    ("suitcase-carry","سوت‌کیس کری","Suitcase Carry","carry","intermediate","carry","obliques","forearms","dumbbell"),
    ("kettlebell-swing","تاب کتل‌بل","Kettlebell Swing","power","intermediate","power","glutes","hamstrings","kettlebell"),
    ("box-jump","پرش روی باکس","Box Jump","power","advanced","power","quadriceps","glutes","box"),
    ("medicine-ball-slam","کوبیدن توپ پزشکی","Medicine Ball Slam","power","intermediate","power","full_body","abs","medicine_ball"),
    ("band-pull-apart","باز کردن کش روبه‌رو","Band Pull-apart","horizontal_pull","beginner","activation","rear_delts","upper_back","resistance_band"),
];

PATTERN_CUES = {
    "horizontal_push": ("در مسیر کنترل‌شده فشار بده و شانه‌ها را از بالا انداختن یا جلو راندن ناگهانی حفظ کن.",
                        "Press through a controlled range and avoid abruptly shrugging or rolling the shoulders forward."),
    "vertical_push": ("وزنه را بدون تاب دادن تنه در مسیر کنترل‌شده بالای سر ببر؛ دامنه باید بدون درد باشد.",
                      "Press overhead without torso swing; use a pain-free, controlled range."),
    "horizontal_pull": ("حرکت را با کشیدن آرنج‌ها و کنترل برگشت انجام بده؛ از چرخاندن تنه برای کمک گرفتن پرهیز کن.",
                        "Drive the elbows and control the return; avoid rotating the torso to create momentum."),
    "vertical_pull": ("بدن را پایدار نگه دار و کشش را کنترل کن؛ از ضربه و تاب شدید بدن استفاده نکن.",
                      "Keep the body stable and control the pull; avoid kipping or excessive swinging."),
    "squat": ("پاها را پایدار نگه دار و زانوها را هم‌راستا با مسیر پنجه‌ها حرکت بده؛ عمق را با کنترل انتخاب کن.",
              "Keep the feet stable and track the knees with the toes; choose a depth you can control."),
    "hinge": ("حرکت را از مفصل ران آغاز کن و ستون فقرات را در وضعیت خنثی و قابل‌کنترل نگه دار.",
              "Initiate from the hips and maintain a controlled, neutral spinal position."),
    "lunge": ("گام و تعادل را کنترل کن و زانوی جلو را در راستای پا نگه دار.",
              "Control the step and balance, keeping the front knee aligned with the foot."),
    "isolation": ("مفصل هدف را کنترل کن و از شتاب دادن یا تاب دادن بدن برای جابه‌جایی وزنه خودداری کن.",
                  "Control the target joint and avoid using momentum or body swing to move the load."),
    "core": ("تنه را پایدار نگه دار و تنفس را حبس نکن؛ حرکت را بدون جبران از کمر انجام بده.",
             "Keep the trunk stable and continue breathing; avoid compensating through the lower back."),
    "carry": ("در مسیر کوتاه و کنترل‌شده راه برو، تنه را صاف نگه دار و شانه‌ها را بالا نکش.",
              "Walk with controlled steps, keep the trunk upright, and do not shrug the shoulders."),
    "power": ("ابتدا تکنیک را با شدت کم تمرین کن؛ کیفیت فرود و کنترل بدن بر ارتفاع یا سرعت اولویت دارد.",
              "Learn the technique at low intensity first; landing quality and body control take priority over height or speed."),
}

def seed_exercise_catalog():
    """Insert the 100 starter records idempotently; seeded exercises remain drafts."""
    timestamp = database.now()
    with database.db() as connection:
        for slug, names in MUSCLES.items():
            fa, en, group = names
            connection.execute(
                """INSERT INTO muscles(slug,name_fa,name_en,muscle_group)
                   VALUES(?,?,?,?) ON CONFLICT(slug) DO NOTHING""",
                (slug, fa, en, group),
            )
        for slug, names in EQUIPMENT.items():
            fa, en = names
            connection.execute(
                """INSERT INTO equipment(slug,name_fa,name_en)
                   VALUES(?,?,?) ON CONFLICT(slug) DO NOTHING""",
                (slug, fa, en),
            )

        for row in EXERCISES:
            slug, name_fa, name_en, pattern, difficulty, exercise_type, primary, secondary, equipment = row
            fa_cue, en_cue = PATTERN_CUES[pattern]
            description_fa = f"حرکت در الگوی {pattern}؛ اجرای دقیق باید پیش از انتشار توسط مربی بازبینی شود."
            description_en = f"{pattern.replace('_', ' ').title()} pattern exercise; exact execution must be reviewed by a coach before publication."
            cursor = connection.execute(
                """INSERT INTO exercises
                   (slug,name_fa,name_en,description_fa,description_en,difficulty,
                    exercise_type,movement_pattern,status,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(slug) DO NOTHING RETURNING id""",
                (slug,name_fa,name_en,description_fa,description_en,difficulty,
                 exercise_type,pattern,"draft",timestamp,timestamp),
            )
            inserted = cursor.fetchone()
            exercise = connection.execute(
                "SELECT id FROM exercises WHERE slug=?", (slug,)
            ).fetchone()
            exercise_id = exercise["id"]
            for muscle_slug, role in ((primary, "primary"), (secondary, "secondary")):
                if muscle_slug == "—":
                    continue
                muscle = connection.execute(
                    "SELECT id FROM muscles WHERE slug=?", (muscle_slug,)
                ).fetchone()
                connection.execute(
                    """INSERT INTO exercise_muscles(exercise_id,muscle_id,role)
                       VALUES(?,?,?) ON CONFLICT(exercise_id,muscle_id) DO NOTHING""",
                    (exercise_id,muscle["id"],role),
                )
            equipment_row = connection.execute(
                "SELECT id FROM equipment WHERE slug=?", (equipment,)
            ).fetchone()
            connection.execute(
                """INSERT INTO exercise_equipment(exercise_id,equipment_id,requirement)
                   VALUES(?,?,?) ON CONFLICT(exercise_id,equipment_id) DO NOTHING""",
                (exercise_id,equipment_row["id"],"required"),
            )
            for language, cue in (("fa",fa_cue),("en",en_cue)):
                connection.execute(
                    """INSERT INTO exercise_instructions
                       (exercise_id,language,step_number,instruction)
                       VALUES(?,?,?,?) ON CONFLICT(exercise_id,language,step_number) DO NOTHING""",
                    (exercise_id,language,1,cue),
                )
    return len(EXERCISES)
