"""Planejamento de folhas e composição de prompts, sem dependência do editor."""
from itertools import groupby

from .document import MAX_FRAMES, dimensions


ACTIONS = {
    "still": ("Pose única", 1, "Mostre a ação ou a expressão solicitada numa silhueta clara."),
    "idle": ("Repouso", 4, "Guarda, respiração discreta, volta à guarda."),
    "walk": ("Caminhada", 8, "Contato, apoio, passagem e elevação. Alterne os pés e revise a emenda."),
    "run": ("Corrida", 8, "Inclinação, apoio, impulso e fase aérea. Alterne as pernas e confira o contato com o chão."),
    "jump": ("Pulo", 6, "Guarda, compressão, impulso, ápice com joelhos recolhidos, queda e pouso."),
    "double_jump": ("Pulo duplo", 8, "Mostre dois impulsos distintos, com mudança de pose no segundo impulso no ar e um só pouso."),
    "attack": ("Ataque", 6, "Guarda, antecipação, passagem rápida, contato, extensão e retorno."),
    "jump_attack": ("Ataque aéreo", 7, "Impulso, preparo no ar, golpe, compensação do tronco, queda, contato e recuperação."),
    "crouch": ("Agachar", 4, "Baixe o quadril entre os pés apoiados, sustente a pose e volte à guarda."),
    "land": ("Aterrissagem", 4, "Descida, primeira bota no chão, joelhos absorvendo o peso e recuperação."),
    "climb": ("Escalada", 6, "Alterne os apoios dianteiros e traseiros. Mantenha pata ou mão em contato com a superfície até transferir o peso."),
}
DIRECTIONS = {"L": "direita", "O": "esquerda", "S": "frente", "N": "costas"}
LANDING = ("jump", "double_jump", "jump_attack", "land")
ATTACK = ("attack", "jump_attack")
EFFECTS = {
    "landing_weight": ("Peso no pouso", LANDING, "Dê destaque ao contato da bota. Uma compressão breve do corpo antecede a recuperação."),
    "landing_dust": ("Poeira no pouso", LANDING, "A poeira nasce no contato com o chão, abre para os lados e se dissipa. Mantenha o efeito em camada própria, com âncora no pé."),
    "sword_arc": ("Rastro da lâmina", ATTACK, "Use um arco breve que siga a ponta da lâmina durante o golpe, em camada própria."),
    "hit_sparks": ("Faíscas no impacto", ATTACK, "As faíscas aparecem no quadro de contato e se dissipam depois, em camada própria, com âncora na ponta da arma."),
}
TIMING = {
    "idle": (150, 120, 130, 150),
    "jump": (130, 90, 65, 105, 75, 100),
    "double_jump": (115, 85, 65, 95, 58, 90, 70, 105),
    "attack": (145, 115, 55, 72, 90, 125),
    "jump_attack": (110, 90, 70, 56, 85, 95, 110),
    "land": (80, 55, 90, 115),
}
CELLS_PER_SHEET = 12
MAX_SHEETS = 12
MIN_CELLS, MAX_CELLS = 1, 16
DEFAULTS = {"subject": "Raposa espadachim com capa verde e focinho claro", "width": 96, "height": 96,
            "actions": ["jump"], "directions": ["L"], "effects": ["landing_weight"],
            "sheet_count": 1, "colors": 24, "frames_per_action": {}, "frames_per_direction": None, "notes": ""}


def options_catalog():
    return {
        "defaults": {**DEFAULTS, **{name: value.copy() for name, value in DEFAULTS.items()
                                   if isinstance(value, (dict, list))}},
        "actions": [{"id": key, "name": title, "default_frames": count, "description": hint}
                    for key, (title, count, hint) in ACTIONS.items()],
        "directions": DIRECTIONS.copy(),
        "effects": [{"id": key, "name": title, "actions": list(compatible)}
                    for key, (title, compatible, _) in EFFECTS.items()],
        "limits": {"sheets": MAX_SHEETS, "cells_per_sheet": CELLS_PER_SHEET, "frames": MAX_FRAMES,
                   "frames_per_action": [MIN_CELLS, MAX_CELLS], "colors": [2, 64], "pixels": [1, 256]},
    }


def _ids(value, choices, label, required=False):
    if (not isinstance(value, list) or (required and not value)
            or any(not isinstance(key, str) or key not in choices for key in value)
            or len(set(value)) != len(value)):
        raise ValueError(f"Selecione {label} válidos e sem repetições.")
    return [key for key in choices if key in value]


def _text(value, maximum, label, required=False):
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value or (required and not value.strip()):
        raise ValueError(f"Informe {label} em até {maximum} caracteres.")
    return value.strip()


def _integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Informe {label} entre {minimum} e {maximum}.")
    return value


def sheet_limits(total):
    return (total + CELLS_PER_SHEET - 1) // CELLS_PER_SHEET, min(MAX_SHEETS, total)


def normalize(options):
    if not isinstance(options, dict) or set(options) - DEFAULTS.keys():
        raise ValueError("Há opções desconhecidas no configurador.")
    settings = {**DEFAULTS, **options}
    dimensions(settings["width"], settings["height"])
    settings["subject"] = _text(settings["subject"], 240, "a descrição do personagem", True)
    settings["notes"] = _text(settings["notes"], 2000, "as instruções extras")
    actions = settings["actions"] = _ids(settings["actions"], ACTIONS, "movimentos", True)
    settings["directions"] = _ids(settings["directions"], DIRECTIONS, "direções", True)
    if "effects" not in options:
        settings["effects"] = [key for key in DEFAULTS["effects"] if set(actions).intersection(EFFECTS[key][1])]
    settings["effects"] = _ids(settings["effects"], EFFECTS, "efeitos")
    for key in settings["effects"]:
        title, compatible, _ = EFFECTS[key]
        if not set(actions).intersection(compatible):
            raise ValueError(f"Selecione uma ação compatível com {title}.")
    counts = settings["frames_per_action"]
    if not isinstance(counts, dict) or set(counts) - set(actions):
        raise ValueError("Ajuste a quantidade de quadros só para as ações selecionadas.")
    common_count = settings.pop("frames_per_direction")
    if common_count is not None:
        _integer(common_count, 2, MAX_CELLS, "os quadros por direção")
    settings["frames_per_action"] = {
        key: _integer(counts.get(key, ACTIONS[key][1] if key == "still" else common_count or ACTIONS[key][1]),
                      1 if key == "still" else 2,
                      1 if key == "still" else MAX_CELLS, "os quadros por ação")
        for key in actions
    }
    total = sum(settings["frames_per_action"].values()) * len(settings["directions"])
    _integer(total, MIN_CELLS, MAX_FRAMES, "o total de quadros")
    if "sheet_count" not in options:
        settings["sheet_count"] = sheet_limits(total)[0]
    _integer(settings["sheet_count"], *sheet_limits(total), "o número de folhas para esse total")
    _integer(settings["colors"], 2, 64, "o limite de cores")
    return settings


def _sheet_note(page):
    entries = []
    for (action, direction), run in groupby(page["cells"], key=lambda c: (c["action"], c["direction"])):
        cells = list(run)
        first, last = cells[0], cells[-1]
        steps = str(first["pose"]) if len(cells) == 1 else f'{first["pose"]}–{last["pose"]}'
        entries.append(f'  {ACTIONS[action][0]} para {DIRECTIONS[direction]}, poses {steps} de {first["poses"]}.')
    return (f'Folha {page["number"]:02d} · {page["columns"]} colunas × {page["rows"]} linhas, '
            f'{len(page["cells"])} células preenchidas.\n' + "\n".join(entries)
            + "\n  Leia da esquerda para a direita, depois de cima para baixo. Células vagas ficam transparentes.")


def plan_sheets(settings):
    def duration(action, step, count):
        timing = TIMING.get(action)
        if not timing:
            return {"walk": 95, "run": 72, "climb": 110}.get(action, 110)
        return timing[round((step - 1) * (len(timing) - 1) / (count - 1))]

    cells = [{"action": action, "direction": direction, "pose": step, "poses": count,
              "duration_ms": duration(action, step, count)}
             for action, count in settings["frames_per_action"].items() for direction in settings["directions"]
             for step in range(1, count + 1)]
    sheets = []
    regular, remainder = divmod(len(cells), settings["sheet_count"])
    offset = 0
    for number in range(1, settings["sheet_count"] + 1):
        length = regular + (number <= remainder)
        columns = min(3, length)
        sheets.append({"number": number, "columns": columns, "rows": (length + columns - 1) // columns,
                       "cells": cells[offset:offset + length]})
        offset += length
    return sheets, len(cells)


def compose(options, template=None):
    settings = normalize(options)
    if template is not None and template.is_example:
        raise ValueError("Este exemplo tem um personagem e movimentos próprios. Copie o texto completo ou escolha um guia.")
    width, height = settings["width"], settings["height"]
    sheets, total = plan_sheets(settings)
    animated = any(action != "still" for action in settings["actions"])
    base = (
        f'Assunto: {settings["subject"]}.\n'
        "Use a mesma referência, escala e iluminação em todas as folhas. Para personagens, aprove a pose neutra "
        "e confira a direção do olhar. Mantenha o lado em que cada acessório é usado. Redesenhe o que aparece "
        "quando partes se movem e deixe margem para a pose mais ampla.\n"
        f"Destino: quadros RGBA de {width}×{height} px nativos, paleta compartilhada de até {settings['colors']} cores. "
        "Gere poses completas em células iguais, com fundo transparente e sem texto, molduras ou sombras de fundo. "
        "Recorte cada célula inteira na mesma escala, preserve a origem da grade e confira em 1×.\n"
    )
    if animated:
        base += (
            "\nESCALA E APOIO\n"
            "Aprove uma pose neutra por direção. Anote na resolução final o tamanho da cabeça ou do capacete e a "
            "linha de chão (Y) do pé plantado. Use essas medidas e a mesma pose de referência em todas as folhas. "
            "Mantenha o tamanho das partes rígidas quando as pernas dobram. Preserve as margens e a origem da célula "
            "durante a passagem de uma folha à outra. Se a ação continuar na folha seguinte, mostre a última pose "
            "aprovada como referência adicional.\n"
            "Nos contatos com o piso, mantenha a sola na mesma linha Y. Em pulo e corrida, deixe o espaço sob a bota "
            "variar na fase aérea. Na escalada, compare os apoios com o cenário. Para caminhada no lugar, confira "
            "o pé contra o avanço do cenário. Guarde poeira, rastro da lâmina e faíscas em camadas de efeito separadas.\n"
        )
    if settings["notes"]:
        base += "\nInstruções extras:\n" + settings["notes"] + "\n"
    if template is not None:
        reference = _text(template.text, 6000, "o texto de referência")
        base += ("\nGuia de técnica opcional:\n" + reference
                 + "\nAplique só as técnicas relevantes. O assunto, os tamanhos, as ações, as folhas e os efeitos deste "
                   "pedido têm prioridade sobre os exemplos e campos entre colchetes do guia.\n")

    def directions_and_actions(keys):
        rules = [f"- {ACTIONS[key][0]}: {ACTIONS[key][2]}" for key in keys]
        rules.extend(f"- {EFFECTS[key][2]}" for key in settings["effects"]
                     if set(keys).intersection(EFFECTS[key][1]))
        return "AÇÕES E DETALHES\n" + "\n".join(rules)

    finish = "MONTAGEM NO ESTÚDIO\n"
    finish += (
        "Antes de expandir para todas as folhas, reproduza uma prova curta com as poses de contato e os extremos "
        "do movimento. Confira o rosto, a escala da cabeça e a trajetória dos pés em 1×. "
        "Ao usar folhas de imagem, rode review_sprite_prompt_sheets pelo MCP e confira os avisos por folha e célula. "
        "Use review_animation_geometry se as poses tiverem sido desenhadas no Editor. "
        "Revise e repita apenas a tomada que falhar. Monte os clipes com suas durações e confira a reprodução "
        "na janela. Salve um único projeto editável .pixelstudio. Confira o gesto também com os efeitos ocultos."
    ) if animated else "Mostre a pose em 1× e salve um único projeto editável .pixelstudio."
    sheet_quantity = "1 folha" if len(sheets) == 1 else f"{len(sheets)} folhas"
    full = (f"Gere {sheet_quantity} com {total} quadros no total.\n\n" + base
            + "\n" + directions_and_actions(settings["actions"]) + "\n\nPLANO DE FOLHAS\n"
            + "\n\n".join(_sheet_note(page) for page in sheets) + "\n\n" + finish)
    for page in sheets:
        keys = list(dict.fromkeys(cell["action"] for cell in page["cells"]))
        page["prompt"] = ("Gere somente a folha descrita abaixo, usando a mesma referência de personagem.\n\n"
                          + base + "\n" + directions_and_actions(keys) + "\n\n" + _sheet_note(page))
    return {"options": settings, "total_frames": total, "sheets": sheets, "prompt": full,
            "template": template.filename if template else None}
