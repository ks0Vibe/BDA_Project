"""Шесть слайдов PPTX и PDF из сохранённых результатов; исходные данные не нужны."""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle, FancyBboxPatch
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
NAVY, TEAL, GRAY, PALE, WHITE, LIGHT = '251442', '7700FF', '6B6478', 'EDE2FF', 'FFFFFF', 'F7F5FA'


class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = Inches(13.333), Inches(7.5)
        self.pages, self.notes = [], []

    def slide(self, dark=False):
        self.current = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.current.background.fill.solid()
        self.current.background.fill.fore_color.rgb = RGBColor.from_string(NAVY if dark else LIGHT)
        self.ops = []
        self.pages.append((dark, self.ops))
        number = len(self.pages)
        self.text(.55, .23, 10, .25, 'РТК ИТ  /  УЧЕБНЫЙ ПРОЕКТ BDA', 10, 'FF6B2B' if dark else TEAL, bold=True)
        self.text(.55, 7.1, 11, .2, 'ПРОГНОЗ ОТТОКА  ·  TDG GENERATOR  ·  СИНТЕТИЧЕСКИЕ ДАННЫЕ', 9, GRAY)
        self.text(12.05, 7.04, .8, .3, f'{number:02d} / 06', 11, WHITE if dark else NAVY)

    def rect(self, x, y, w, h, color, radius=False):
        shape = self.current.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                             Inches(x), Inches(y), Inches(w), Inches(h))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string(color)
        shape.line.fill.background()
        if radius:
            shape.adjustments[0] = .08
        self.ops.append(('rect', x, y, w, h, color))

    def text(self, x, y, w, h, text, size=18, color=NAVY, bold=False):
        box = self.current.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, line in enumerate(text.split('\n')):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = line
            p.font.name = 'Arial'
            p.font.size = Pt(size)
            p.font.bold = bold
            p.font.color.rgb = RGBColor.from_string(color)
            p.space_after = Pt(0)
            p.line_spacing = 1.12
        self.ops.append(('text', x, y, w, h, text, size, color, bold))

    def note(self, text):
        self.current.notes_slide.notes_text_frame.text = text
        self.notes.append(text)

    def render(self):
        self.prs.save(ROOT / 'presentation.pptx')
        preview = ROOT / 'deliverables/slides_preview'
        preview.mkdir(parents=True, exist_ok=True)
        with PdfPages(ROOT / 'presentation.pdf') as pdf:
            for i, (dark, ops) in enumerate(self.pages, 1):
                fig = plt.figure(figsize=(13.333, 7.5), facecolor='#' + (NAVY if dark else LIGHT))
                ax = fig.add_axes([0, 0, 1, 1])
                ax.set(xlim=(0, 13.333), ylim=(7.5, 0))
                ax.axis('off')
                for op in ops:
                    if op[0] == 'rect':
                        _, x, y, w, h, color = op
                        ax.add_patch(Rectangle((x, y), w, h, color='#' + color, linewidth=0))
                    else:
                        _, x, y, w, h, text, size, color, bold = op
                        ax.text(x, y + size / 72 * .08, text, fontsize=size, color='#' + color,
                                fontfamily='DejaVu Sans', fontweight='bold' if bold else 'normal',
                                va='top', ha='left', linespacing=1.12)
                pdf.savefig(fig, facecolor=fig.get_facecolor())
                fig.savefig(preview / f'slide_{i}.png', dpi=130, facecolor=fig.get_facecolor())
                plt.close(fig)
        (ROOT / 'docs/defense_notes.md').write_text('# Заметки к защите\n\n' + '\n\n'.join(
            f'## Слайд {i}\n\n{text}' for i, text in enumerate(self.notes, 1)) + '\n', encoding='utf-8')


def architecture_png():
    fig, ax = plt.subplots(figsize=(15, 8))
    ax.set(xlim=(0, 15), ylim=(0, 8))
    ax.axis('off')
    fig.patch.set_facecolor('#' + LIGHT)
    ax.text(.4, 7.5, 'Прогноз оттока: от источников до модели и BI', fontsize=22,
            weight='bold', color='#' + NAVY)

    def box(x, y, text, pale=False):
        ax.add_patch(FancyBboxPatch((x, y), 2.45, 1.15, boxstyle='round,pad=0.07',
                     facecolor='#' + (PALE if pale else WHITE), edgecolor='#BFB1D0'))
        ax.text(x + 1.225, y + .575, text, ha='center', va='center', fontsize=11, color='#' + NAVY)

    def arrow(a, b):
        ax.annotate('', xy=b, xytext=a, arrowprops={'arrowstyle': '->', 'color': '#' + TEAL, 'lw': 2})

    top = [('TDG Generator\nCDR / tickets / telemetry', False),
           ('Bronze: CSV / JSONL\nMANIFEST + SHA-256', False),
           ('Очистка → Silver\nParquet / карантин / DQ', False),
           ('Gold: 24 признака\ntrain / validation / test', False),
           ('LR / RF / XGBoost\nВыбор на validation', True)]
    for i, (text, pale) in enumerate(top):
        x = .4 + i * 2.95
        box(x, 5.2, text, pale)
        if i:
            arrow((x - .5, 5.775), (x, 5.775))
    bottom = [('Streamlit BI\nМетрики / риски / CSV', True),
              ('PostgreSQL\nВерсии и прогнозы', False),
              ('Проверка SHA-256\nАтомарная публикация', False),
              ('Pipeline model.joblib\nПризнаки / порог / метрики', True),
              ('Отложенный test\nROC-AUC / AP / ошибки', False)]
    for i, (text, pale) in enumerate(bottom):
        x = .4 + i * 2.95
        box(x, 2.9, text, pale)
        if i:
            arrow((x, 3.475), (x - .5, 3.475))
    arrow((13.425, 5.2), (13.425, 4.05))
    ax.text(.4, 1.65, 'DVC: data/features.parquet  •  Локальный remote / подключение Google Drive',
            fontsize=14, color='#' + NAVY)
    ax.text(.4, 1.03, 'Docker Compose: pipeline + db + bi  •  GitHub Actions: pytest + сборка образов',
            fontsize=14, color='#' + NAVY)
    ax.text(.4, .4, 'churn_truth используется только для метки. Spark — отдельный дополнительный этап.',
            fontsize=11, color='#' + GRAY)
    fig.savefig(ROOT / 'architecture.png', dpi=180, bbox_inches='tight', facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    summary = json.loads((ROOT / 'deliverables/models/metrics.json').read_text())
    passport = json.loads((ROOT / 'deliverables/run.json').read_text())['source_passport']
    winner = summary['winner']
    met = summary['models'][winner]['test']
    deck = Deck()

    # 1. Титул
    deck.slide(dark=True)
    deck.rect(.6, 1.05, .1, 1.65, 'FF6B2B')
    deck.text(.95, 1.02, 11.6, 1.7, 'Прогноз оттока\nабонентов связи', 40, WHITE, True)
    deck.text(.95, 3.12, 11.5, .7, 'Big Data Analytics · итоговый проект', 23, 'D8C8EE')
    for x, value, label in [(1.0, '30 дней', 'горизонт прогноза'),
                             (5.0, '50 000', 'абонентов TDG'), (9.1, '180', 'дней наблюдений')]:
        deck.text(x, 4.45, 3.3, .9, value, 40, WHITE, True)
        deck.text(x, 5.5, 3.3, .5, label, 17, 'D8C8EE')
    deck.text(.95, 6.35, 11.5, .4, 'ks0Vibe  ·  github.com/ks0Vibe/BDA_Project  ·  2026', 15, 'D8C8EE')
    deck.note('Учебный проект прогнозирует уход абонента в следующие 30 суток. '
              'Все данные синтетические и воспроизводятся локальным TDG Generator. '
              'Автор репозитория: ks0Vibe. Демо доступно через Docker Compose.')

    # 2. Проблема и задача
    deck.slide()
    deck.text(.55, .9, 12.1, .7, 'Найти риск ухода до потери клиента', 31, NAVY, True)
    deck.text(.65, 1.95, 5.8, .5, 'Проблема', 22, TEAL, True)
    deck.text(.65, 2.65, 5.8, 1.6,
              'Снижение активности и проблемы сети\nвидны в разных источниках.\nПоддержке нужна единая очередь\nклиентов по риску.', 19, NAVY)
    deck.text(7.0, 1.95, 5.6, .5, 'Задача модели', 22, TEAL, True)
    deck.text(7.0, 2.65, 5.6, 1.6,
              'По доступной истории оценить уход\nв следующие 30 суток и выбрать порог\nс учётом цены пропущенного оттока.', 20, NAVY)
    deck.rect(.55, 4.8, 12.2, 1.3, PALE, True)
    deck.text(.85, 5.02, 11.6, .8,
              f"{passport['rows']['cdr']/1e6:.2f} млн CDR · {passport['rows']['tickets']:,} обращений · "
              f"{passport['rows']['telemetry']/1e6:.2f} млн записей телеметрии\n24 признака: активность, обращения и качество сети.".replace(',', ' '), 19, NAVY)
    deck.note('Объединяем CDR, обращения в поддержку и телеметрию сети. '
              'Целевая переменная берётся из фактической синтетической даты ухода. '
              'Модель ранжирует клиентов; экономический эффект удержания не измерялся.')

    # 3. Архитектура
    deck.slide()
    deck.text(.55, .9, 12.1, .7, 'От источников до сохранённой модели и BI', 29, NAVY, True)
    cards = [('Источники', 'TDG: CDR, tickets,\ntelemetry; CSV / JSONL'),
             ('Очистка', 'Silver Parquet,\nDQ и карантин'),
             ('Признаки', 'Gold: train / val / test\nОкна и cutoff'),
             ('Обучение', 'LR / RF / XGBoost\nМодель и порог на val')]
    for i, (title, body) in enumerate(cards):
        x = .55 + i * 3.13
        deck.rect(x, 2.2, 2.83, 1.65, WHITE, True)
        deck.text(x+.17, 2.4, 2.5, .4, title, 20, TEAL, True)
        deck.text(x+.17, 3.05, 2.5, .65, body, 15, NAVY)
        if i < 3:
            deck.text(x+2.85, 2.8, .25, .4, '›', 23, TEAL, True)
    deck.rect(.55, 4.35, 12.2, 1.2, PALE, True)
    deck.text(.8, 4.6, 11.7, .8, 'Test → model.joblib + метрики → SHA-256 → публикация\nПрогнозы → PostgreSQL → Streamlit BI: метрики, очередь риска, выгрузка CSV', 19, NAVY)
    deck.text(.75, 6.0, 11.8, .65, 'DVC: snapshot признаков · Docker Compose: 3 сервиса · GitHub Actions: pytest и образы', 16, GRAY)
    deck.note('Сырой слой проверяется по MANIFEST, очистка выполняется по дневным партициям. '
              'Признаки доступны строго до cutoff. Метки формируются отдельно из churn_truth. '
              'Pipeline хранит все преобразования; отдельный scaler при прогнозе не нужен. '
              'Compose публикует прогнозы транзакцией в PostgreSQL, BI читает эту витрину. '
              'Локальный remote DVC проверен; Google Drive подключается после авторизации владельца.')

    # 4. Демо и результаты
    deck.slide()
    deck.text(.55, .9, 12.1, .7, f'{winner}: результаты на будущем периоде', 29, NAVY, True)
    deck.rect(.55, 2.05, 7.35, 2.95, WHITE, True)
    deck.text(.8, 2.3, 3.5, .4, 'Модель', 15, GRAY, True)
    deck.text(4.4, 2.3, 1.5, .4, 'Val AUC', 15, GRAY, True)
    deck.text(6.0, 2.3, 1.5, .4, 'Test AUC', 15, GRAY, True)
    for i, (name, values) in enumerate(summary['models'].items()):
        y = 3.0 + i * .63
        deck.text(.8, y, 3.5, .45, name, 18, NAVY, name == winner)
        deck.text(4.4, y, 1.5, .45, f"{values['validation']['roc_auc']:.3f}", 20, NAVY)
        deck.text(6.0, y, 1.5, .45, f"{values['test']['roc_auc']:.3f}", 20, TEAL, True)
    for i, (label, value) in enumerate([('ROC-AUC', met['roc_auc']), ('AP', met['average_precision']),
                                       ('Recall', met['recall']), ('Precision', met['precision'])]):
        x, y = 8.25 + (i % 2) * 2.3, 2.05 + (i // 2) * 1.55
        deck.rect(x, y, 2.15, 1.4, PALE, True)
        deck.text(x+.17, y+.1, 1.8, .65, f'{value:.3f}', 30, TEAL, True)
        deck.text(x+.17, y+.92, 1.8, .35, label, 15, NAVY)
    deck.text(.75, 5.45, 11.8, .55, 'Демо: docker compose up --build → http://localhost:8501', 21, NAVY, True)
    deck.text(.75, 6.17, 11.8, .45, 'В BI: метрики → распределение риска → клиенты → CSV. Порог выбран на validation.', 16, GRAY)
    deck.note(f"Выбран {winner} по validation ROC-AUC. На test: AUC {met['roc_auc']:.4f}, "
              f"AP {met['average_precision']:.4f}, recall {met['recall']:.4f}, precision {met['precision']:.4f}. "
              'Показываем localhost:8501 после завершения pipeline: версию, графики и выгрузку. '
              'Около 2,6% абонентов в test ушли; поэтому дополнительно к AUC нужны AP и precision/recall. '
              'Порог минимизирует FP + 15 × FN на validation, цены условные.')

    # 5. Надёжность
    deck.slide()
    deck.text(.55, .9, 12.1, .7, 'Надёжность: данные, запуск и доставка', 30, NAVY, True)
    for x, title, text in [(.55, 'Корректность данных',
        'Train → validation → test по времени\nretention_contact и ID исключены\nИмпутация и scaler обучаются на train\nПовреждённые строки — в карантин'),
        (6.85, 'Воспроизводимость и доставка',
        'SHA-256 входов и артефактов\nStaging, lock и проверяемый кэш\nPostgreSQL: транзакция и повтор записи\nCI на push: pytest и сборка образов')]:
        deck.rect(x, 2.1, 5.9, 3.6, PALE if x > 1 else WHITE, True)
        deck.text(x+.25, 2.4, 5.4, .55, title, 21, TEAL, True)
        deck.text(x+.25, 3.25, 5.4, 2.1, text, 18, NAVY)
    deck.text(.75, 6.1, 11.7, .6, 'DVC хранит версию data/features.parquet; Git хранит код и указатель на данные.', 17, GRAY)
    deck.note('Тесты проверяют временные границы, запрет утечки и выбор порога. '
              'Проверка артефактов распознаёт повреждения. Повторный запуск использует кэш. '
              'При ошибке загрузки PostgreSQL откатывает транзакцию; повтор не создаёт дубли. '
              'В CI отдельный PostgreSQL-сервис запускает интеграционные тесты. '
              'Образы pipeline и BI собираются на каждый push; публикация в registry не настроена.')

    # 6. Улучшения и выводы
    deck.slide(dark=True)
    deck.text(.65, 1.0, 12.0, .8, 'Результат и следующие шаги', 34, WHITE, True)
    deck.text(.85, 2.3, 11.7, 1.15, 'Готов воспроизводимый путь:\nисточники → признаки → модель → прогнозы → BI.', 27, WHITE, True)
    deck.rect(.85, 4.0, .08, 2.2, 'FF6B2B')
    deck.text(1.15, 4.05, 11.1, 1.95,
              '01  Реальные CRM-метки и дополнительные временные backtests\n02  Калибровка риска и мониторинг качества / дрейфа\n03  A/B-тест удержания и проверка экономического эффекта\n04  Google Drive remote и замеры Spark на кластерных объёмах', 21, 'D8C8EE')
    deck.note('Репозиторий содержит исходники, Compose, CI, DVC snapshot, сохранённый Pipeline, '
              'отчёты и материалы защиты. На синтетических данных проверен технический конвейер. '
              'Для практического применения нужны реальные метки, калибровка и A/B-тест. '
              'Google Drive требует подключения аккаунта владельца. Промышленный SLA не измерялся.')
    deck.render()
    architecture_png()
    print('Созданы presentation.pptx, presentation.pdf: 6 слайдов; architecture.png; заметки к защите')


if __name__ == '__main__':
    main()
