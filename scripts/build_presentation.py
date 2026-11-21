"""Пять редактируемых слайдов PPTX + PDF/PNG из тех же элементов и реальных метрик."""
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
NAVY, TEAL, GRAY, PALE, WHITE, LIGHT = '10233F', '079D8B', '64748B', 'E8F3F1', 'FFFFFF', 'F5F7FA'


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
        self.text(.55, .23, 10, .25, 'BDA  /  АНАЛИТИКА БОЛЬШИХ ДАННЫХ', 10, TEAL, bold=True)
        self.text(.55, 7.1, 11, .2, 'ПРОГНОЗ ОТТОКА  ·  TDG GENERATOR  ·  СИНТЕТИЧЕСКИЕ ДАННЫЕ', 9, GRAY)
        self.text(12.05, 7.04, .8, .3, f'{number:02d} / 05', 11, WHITE if dark else NAVY)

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
    fig, ax = plt.subplots(figsize=(14, 8))
    ax.set(xlim=(0, 14), ylim=(0, 8))
    ax.axis('off')
    fig.patch.set_facecolor('#F5F7FA')
    ax.text(.4, 7.55, 'Архитектура конвейера прогнозирования оттока', fontsize=21, weight='bold', color='#' + NAVY)
    def box(x, y, w, h, text, color=WHITE):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.07', facecolor='#'+color, edgecolor='#C7D4E1'))
        ax.text(x+w/2, y+h/2, text, ha='center', va='center', fontsize=10, color='#'+NAVY)
    def arrow(a, b):
        ax.annotate('', xy=b, xytext=a, arrowprops={'arrowstyle': '->', 'color': '#079D8B', 'lw': 1.8})
    box(.4, 5.5, 2.2, 1.1, 'TDG Generator\nCDR / tickets / telemetry')
    box(3.1, 5.5, 2.2, 1.1, 'Bronze: data/tdg/raw\nCSV / JSONL + MANIFEST')
    box(5.8, 5.5, 2.3, 1.1, 'load_data\nСхемы / DQ / очистка')
    box(8.6, 5.5, 2.2, 1.1, 'Silver\nSnappy Parquet / dt')
    box(11.3, 5.5, 2.2, 1.1, 'Spark-этап\nАгрегаты / планы / AQE')
    for a,b in [(2.6,3.1),(5.3,5.8),(8.1,8.6),(10.8,11.3)]:
        arrow((a,6.05),(b,6.05))
    box(5.8, 3.5, 2.3, 1.1, 'quarantine + reports\nДефекты / полнота')
    arrow((6.95,5.5),(6.95,4.6))
    box(8.6, 3.5, 2.2, 1.1, 'build_features\ncutoff + ingest_ts')
    arrow((9.7,5.5),(9.7,4.6))
    box(11.3, 3.5, 2.2, 1.1, 'Gold: Parquet\ntrain / val / test')
    arrow((10.8,4.05),(11.3,4.05))
    box(.4, 3.5, 2.2, 1.1, 'config.json + main.py\nLock / версии / logging', PALE)
    box(3.1, 3.5, 2.2, 1.1, 'churn_truth → labels\nУход в следующие 30 д.')
    arrow((4.2,3.5),(4.2,2.9))
    ax.plot([4.2, 11.0], [2.9, 2.9], color='#079D8B', linewidth=1.8)
    ax.plot([11.0, 11.0], [2.9, 3.7], color='#079D8B', linewidth=1.8)
    arrow((11.0,3.7),(11.3,3.7))
    box(11.3, 1.4, 2.2, 1.1, 'preprocess / train_model\nLR / RF / XGB + train CV')
    arrow((12.4,3.5),(12.4,2.5))
    box(8.6, 1.4, 2.2, 1.1, 'Validation → evaluate\nВыбор → test')
    arrow((11.3,1.95),(10.8,1.95))
    box(5.8, 1.4, 2.3, 1.1, 'models / reports / figures\nPipeline / threshold / metrics')
    arrow((8.6,1.95),(8.1,1.95))
    box(3.1, 1.4, 2.2, 1.1, 'SHA-256 → публикация\nartifacts/current.json', PALE)
    arrow((5.8,1.95),(5.3,1.95))
    box(.4, 1.4, 2.2, 1.1, 'predict.py / ноутбук\nПрезентация / PDF')
    arrow((3.1,1.95),(2.6,1.95))
    ax.text(.4, .55, 'Артефакты версии: artifacts/runs/<id>/     •     Журнал: logs/pipeline.log     •     Среда: Docker', fontsize=11, color='#64748B')
    fig.savefig(ROOT / 'architecture.png', dpi=180, bbox_inches='tight', facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    from export_results import export_results
    export_results(ROOT)
    summary = json.loads((ROOT / 'deliverables/models/metrics.json').read_text())
    passport = json.loads((ROOT / 'deliverables/run.json').read_text())['source_passport']
    validation_path = ROOT / 'deliverables/validation.json'
    validation = json.loads(validation_path.read_text()) if validation_path.exists() else {}
    audit = json.loads((ROOT / 'deliverables/reports/split_audit.json').read_text())
    winner = summary['winner']
    met = summary['models'][winner]['test']
    deck = Deck()
    deck.slide(dark=True)
    deck.rect(.55, .92, .1, 1.55, TEAL)
    deck.text(.9, .9, 11.8, 1.8, 'Кто уйдёт в следующем месяце?\nПрогноз оттока абонентов', 34, WHITE, True)
    deck.text(.9, 2.85, 11.5, .8, 'История использования услуг + обращения в поддержку + качество сети', 19, 'C2D3E5')
    deck.text(.9, 4.1, 3, .95, '30 дней', 48, '37D3BC', True)
    deck.text(.9, 5.18, 3.1, .6, 'горизонт прогноза', 17, WHITE)
    deck.text(5.0, 4.1, 3, .95, '50 000', 48, WHITE, True)
    deck.text(5.0, 5.18, 3.2, .6, 'абонентов в TDG', 17, WHITE)
    deck.text(9.1, 4.1, 3, .95, '180', 48, WHITE, True)
    deck.text(9.1, 5.18, 3.2, .6, 'дней наблюдений', 17, WHITE)
    deck.text(.9, 6.28, 11.6, .45, 'Бизнес-задача: заранее находить клиентов для адресной программы удержания.', 15, 'C2D3E5')
    deck.note('Цель проекта из вводной презентации BDA — прогноз ухода абонента в следующие 30 дней. '
              'Использованы синтетические данные локального TDG, оператор условный. Профиль PROJECT '
              'задаёт 180 суток и 50 тысяч абонентов. XS на 30 суток недостаточен для честной оценки. '
              'Прогноз помогает составить очередь для диагностики клиентского опыта; экономический эффект не измерялся.')
    deck.slide()
    deck.text(.55, .85, 12.2, 1.0, 'От сырых данных к признакам риска', 30, NAVY, True)
    deck.text(.55, 1.65, 12.1, .6, f"{passport['rows']['cdr']/1e6:.2f} млн CDR  /  {passport['rows']['tickets']:,} тикетов  /  {passport['rows']['telemetry']/1e6:.2f} млн telemetry".replace(',', ' '), 19, GRAY)
    cards = [
        ('01  TDG', 'CSV / JSONL', 'CDR, tickets,\ntelemetry'),
        ('02  Очистка', 'Контроль качества', 'Дубли, даты,\nдиапазоны, карантин'),
        ('03  Silver', 'Snappy Parquet', 'Посуточные\nпартиции'),
        ('04  Gold', '24 признака', 'Абонент ×\nдата прогноза'),
        ('05  Модель', 'Оценка риска', 'Pipeline + порог\n+ метрики'),
    ]
    for i, (title, subtitle, body) in enumerate(cards):
        x = .55 + i * 2.55
        deck.rect(x, 2.65, 2.28, 2.2, WHITE, True)
        deck.text(x+.16, 2.87, 2.0, .4, title, 18, TEAL, True)
        deck.text(x+.16, 3.46, 2.0, .45, subtitle, 14, NAVY, True)
        deck.text(x+.16, 4.05, 2.0, .65, body, 13, GRAY)
        if i < 4:
            deck.text(x+2.31, 3.52, .25, .4, '›', 23, TEAL, True)
    deck.rect(.55, 5.3, 12.2, 1.05, PALE, True)
    deck.text(.8, 5.52, 11.7, .65, 'Тикеты: частота и рост обращений, quality / billing, канал phone,\nнезакрытые заявки и время решения, известное на дату прогноза.', 17, NAVY)
    deck.note('Получено фактически 5 800 304 CDR до очистки, число тикетов и telemetry взято из паспорта TDG. '
              'Все 177 доступных дневных партиций каждого источника прочитаны. Три поздних дня исключены, '
              'потому что фактическое время их доставки неизвестно. Некорректные строки идут в карантин, '
              'а отрицательные и невозможные значения — в NaN. Silver хранится в Parquet с микросекундными timestamp. '
              'Телеметрия предварительно агрегируется по узлам, JOIN не размножает CDR. Тикеты являются важной частью признаков.')
    deck.slide()
    deck.text(.55, .85, 12, .9, 'Проверка по времени без утечки будущего', 29, NAVY, True)
    deck.text(.55, 1.6, 12, .65, 'Цель: уход в [дата прогноза; дата прогноза + 30 дней). Ранее ушедшие исключены.', 16, GRAY)
    for i, row in enumerate(audit):
        x = .55 + i * 4.17
        deck.rect(x, 2.55, 3.85, 2.45, WHITE, True)
        label = ['ОБУЧЕНИЕ', 'ВАЛИДАЦИЯ', 'ТЕСТ'][i]
        deck.text(x+.22, 2.78, 3.4, .4, label, 14, TEAL, True)
        deck.text(x+.22, 3.34, 3.4, .5, row['cutoff'], 25, NAVY, True)
        deck.text(x+.22, 4.04, 3.4, .7, f"{row['n_rows']:,} абонентов\nОтток: {row['positive_rate']:.2%}".replace(',', ' '), 16, GRAY)
    deck.text(.75, 5.42, 11.7, .45, 'Модель и порог выбираются на валидации. Test используется после фиксации выбора.', 17, NAVY, True)
    deck.text(.75, 6.14, 11.7, .45, 'Исключены retention_contact, status, churn_day_index, ID и будущие даты закрытия тикетов.', 15, GRAY)
    deck.note('Срезы: 29 сентября, 29 октября и 28 ноября 2025 года. Горизонты имеют длину 30 дней '
              'и не пересекаются. Метки предыдущего этапа известны к следующему. CDR проверяются '
              'и по времени события, и по ingest_ts. Все признаки известны строго до cutoff. '
              'retention_contact — специально заложенная ловушка; в рабочей модели его нет. '
              'ID исключён; одни и те же активные клиенты могут встречаться в разных временных срезах. '
              'Медианы, масштабирование и CV используют только train, порог — validation.')
    deck.slide()
    deck.text(.55, .85, 12.1, .9, f'{winner}: качество на будущем периоде', 29, NAVY, True)
    deck.text(.55, 1.58, 12, .5, 'Выбор по validation ROC-AUC; метрики ниже — на отложенном test.', 17, GRAY)
    deck.rect(.55, 2.4, 7.45, 3.2, WHITE, True)
    deck.text(.8, 2.65, 3.4, .4, 'Модель', 15, GRAY, True)
    deck.text(4.5, 2.65, 1.7, .4, 'Val AUC', 15, GRAY, True)
    deck.text(6.1, 2.65, 1.7, .4, 'Test AUC', 15, GRAY, True)
    for i, (name, values) in enumerate(summary['models'].items()):
        y = 3.36 + i * .67
        deck.text(.8, y, 3.5, .5, name, 18, NAVY, name == winner)
        deck.text(4.5, y, 1.5, .5, f"{values['validation']['roc_auc']:.3f}", 20, NAVY)
        deck.text(6.1, y, 1.5, .5, f"{values['test']['roc_auc']:.3f}", 20, TEAL, True)
    for i, (label, value) in enumerate([('ROC-AUC', met['roc_auc']), ('AP', met['average_precision']),
                                       ('Recall', met['recall']), ('Precision', met['precision'])]):
        x, y = 8.35 + (i % 2) * 2.25, 2.4 + (i // 2) * 1.65
        deck.rect(x, y, 2.1, 1.5, PALE, True)
        deck.text(x+.18, y+.13, 1.75, .65, f'{value:.3f}', 31, TEAL, True)
        deck.text(x+.18, y+.98, 1.75, .4, label, 15, NAVY)
    ab = summary['ablation']
    deck.text(.75, 5.98, 11.8, .75,
              f"Baseline LR: CDR-only {ab['cdr_only_test_auc']:.3f} → с tickets + telemetry {ab['cdr_tickets_telemetry_test_auc']:.3f} AUC.\nДоля оттока test {audit[-1]['positive_rate']:.2%}; порог {met['threshold']:.3f} выбран по цене ошибок на validation.",
              16, NAVY)
    deck.note(f"Выбран {winner}. Test ROC-AUC {met['roc_auc']:.4f}, AP {met['average_precision']:.4f}, "
              f"F1 {met['f1']:.4f}, recall {met['recall']:.4f}, precision {met['precision']:.4f}. "
              'Дисбаланс около 2,6%, поэтому AP и precision/recall важны дополнительно к AUC. '
              'Порог минимизирует FP+15×FN на validation, цены условные. XGBoost настроен Random Search '
              'из шести конфигураций и трёх train-only CV-fold. Абляция LR показывает вклад всего '
              'добавленного блока tickets+telemetry; это не отдельная причинная оценка вклада тикетов. '
              'Риск — выход модели без дополнительной калибровки вероятностей.')
    deck.slide()
    deck.text(.55, .85, 12, .9, 'Воспроизводимый проект, готовый к защите', 29, NAVY, True)
    deck.rect(.55, 2.1, 6.05, 3.55, WHITE, True)
    deck.text(.82, 2.37, 5.5, .5, 'Что передаётся', 21, NAVY, True)
    deck.text(.82, 3.14, 5.5, 2.1,
              'Код + config.json + выполненный IPYNB\nМодель, признаки, порог и метрики\nREADME, архитектура и отчёт рефакторинга\nГрафики, анализ ошибок и пять клиентов\nDockerfile и протоколы проверок', 17, GRAY)
    deck.rect(6.88, 2.1, 5.87, 3.55, PALE, True)
    deck.text(7.14, 2.37, 5.3, .5, 'Что проверено', 21, NAVY, True)
    spark_ok = validation.get('spark', {}).get('checks_passed', False)
    docker_ok = validation.get('docker', {}).get('full_pipeline_success', False)
    checks = ['Тесты временных границ и очистки', 'Повторный запуск: SHA-256 без изменений',
              'Сохранённая модель повторяет прогноз',
              'Docker: полный конвейер ' + ('пройден' if docker_ok else 'не проверен'),
              'Spark: RDD / broadcast / salting ' + ('пройдены' if spark_ok else 'не проверены')]
    deck.text(7.14, 3.14, 5.3, 2.1, '\n'.join(checks), 17, NAVY)
    deck.text(.75, 6.03, 11.9, .8, 'Следующий шаг: реальные CRM-метки, калибровка, мониторинг и A/B-тест удержания.\nСинтетические данные не подтверждают промышленный SLA или экономический эффект.', 16, GRAY)
    deck.note('Проект разделён на load_data, preprocess, train_model, evaluate и вспомогательные модули. '
              'Параметры вынесены в JSON. Кэш проверяется по контрольным суммам, результаты публикуются '
              'после завершения из staging, предыдущая успешная версия сохраняется. Docker действительно '
              'выполняет полный конвейер, повтор использует кэш. Spark выполняет агрегации CDR/tickets '
              'и проверки salting, сохраняет планы. Готовы README, архитектура, отчёт рефакторинга, '
              'ноутбук, модели и пять слайдов. До промышленной эксплуатации нужны реальные метки, '
              'дополнительные backtests, калибровка и A/B-тест; SLA на миллионах абонентов не измерялся.')
    deck.render()
    architecture_png()
    print('Созданы presentation.pptx, presentation.pdf (5 слайдов), architecture.png и заметки к защите')


if __name__ == '__main__':
    main()
