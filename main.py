import math
import random
import re
import sys
import unicodedata
from array import array
from types import SimpleNamespace

try:
  import pygame
except ImportError:
  sys.exit("pygame is missing. Install it with:  pip install pygame")

pygame.mixer.pre_init(44100, -16, 1, 512)
pygame.init()

SCREEN_HEIGHT = 270
screen_width = 480
canvas_surface = pygame.Surface((screen_width, SCREEN_HEIGHT))


def round_half_up(value):
  return math.floor(value + 0.5)


ARABIC_LETTER_FORMS, ARABIC_LIGATURES = {}, {}
for code_point in range(0xFE80, 0xFEFD):
  decomposition_parts = unicodedata.decomposition(chr(code_point)).split()
  if len(decomposition_parts) == 2:
    base_letter = chr(int(decomposition_parts[1], 16))
    ARABIC_LETTER_FORMS.setdefault(base_letter, {})[decomposition_parts[0]] = chr(code_point)
  elif len(decomposition_parts) == 3 and decomposition_parts[1] == "0644":
    second_letter = chr(int(decomposition_parts[2], 16))
    ARABIC_LIGATURES.setdefault(second_letter, {})[decomposition_parts[0]] = chr(code_point)

LEFT_TO_RIGHT_PATTERN = re.compile(r"[A-Za-z0-9]+(?:[ /\-.:%]+[A-Za-z0-9]+)*%?")
MIRRORED_BRACKETS = str.maketrans("()[]", ")(][")


def shape_arabic_text(text):
  shaped_characters, index, previous_letter_joins = [], 0, False
  while index < len(text):
    character = text[index]
    next_character = text[index + 1] if index + 1 < len(text) else ""
    if character == "ل" and next_character in ARABIC_LIGATURES:
      form_name = "<final>" if previous_letter_joins else "<isolated>"
      shaped_characters.append(ARABIC_LIGATURES[next_character][form_name])
      previous_letter_joins = False
      index += 2
      continue
    forms = ARABIC_LETTER_FORMS.get(character)
    if not forms:
      shaped_characters.append(character)
      previous_letter_joins = False
    else:
      joins_backward = previous_letter_joins and "<final>" in forms
      next_forms = ARABIC_LETTER_FORMS.get(next_character, {})
      joins_forward = "<initial>" in forms and "<final>" in next_forms
      if joins_backward and joins_forward:
        form_name = "<medial>"
      elif joins_backward:
        form_name = "<final>"
      elif joins_forward:
        form_name = "<initial>"
      else:
        form_name = "<isolated>"
      shaped_characters.append(forms.get(form_name, character))
      previous_letter_joins = joins_forward
    index += 1
  shaped_text = "".join(shaped_characters)
  pieces, last_end = [], 0
  for match in LEFT_TO_RIGHT_PATTERN.finditer(shaped_text):
    pieces.append(shaped_text[last_end : match.start()][::-1].translate(MIRRORED_BRACKETS))
    pieces.append(match.group())
    last_end = match.end()
  pieces.append(shaped_text[last_end:][::-1].translate(MIRRORED_BRACKETS))
  return "".join(reversed(pieces))


sound_is_muted = False
SOUND_CACHE = {}


def play_beep(frequency, duration=0.08, wave_type="sine", volume=0.05):
  if sound_is_muted or not pygame.mixer.get_init():
    return
  cache_key = (frequency, duration, wave_type, volume)
  if cache_key not in SOUND_CACHE:
    sample_rate, _, channel_count = pygame.mixer.get_init()
    sample_count = int(sample_rate * duration)
    samples = array("h")
    for sample_index in range(sample_count):
      phase = (sample_index * frequency / sample_rate) % 1
      if wave_type == "square":
        wave_value = 1 if phase < 0.5 else -1
      elif wave_type == "sawtooth":
        wave_value = 2 * phase - 1
      elif wave_type == "triangle":
        wave_value = 4 * abs(phase - 0.5) - 1
      else:
        wave_value = math.sin(2 * math.pi * phase)
      envelope = volume * (0.001 / volume) ** (sample_index / sample_count)
      samples.extend([int(wave_value * envelope * 32767 * 2)] * channel_count)
    SOUND_CACHE[cache_key] = pygame.mixer.Sound(buffer=samples.tobytes())
  SOUND_CACHE[cache_key].play()


def color_from_hex(hex_code):
  return tuple(int(hex_code[index : index + 2], 16) for index in (1, 3, 5))


def linear_interpolate(start_values, end_values, amount):
  return [value + (end_values[index] - value) * amount for index, value in enumerate(start_values)]


def mix_colors(first_color, second_color, amount):
  return tuple(
    max(0, min(255, round_half_up(value))) for value in linear_interpolate(first_color, second_color, amount)
  )


COLORS = {
  name: color_from_hex(hex_code)
  for name, hex_code in dict(
    ink="#0f172a",
    white="#ffffff",
    dirt="#784b2a",
    grass="#4aa346",
    grass_light="#7ccf68",
    platform="#b9824a",
    platform_top="#e0a867",
    coin="#facc15",
    coin_outline="#a16207",
    enemy="#8a3b2a",
    saw="#cbd5e1",
    saw_highlight="#ef4444",
    blue="#2563eb",
    blue_top="#60a5fa",
    pink="#ec4899",
    pink_top="#f472b6",
    red="#dc2626",
    stem="#f3e3c3",
    dark="#1e293b",
    cloud="#e2e8f0",
    ship="#475569",
    dome="#7dd3fc",
    fire="#f97316",
    gray="#94a3b8",
  ).items()
}


def draw_pixel(x, y, color):
  if 0 <= x < screen_width and 0 <= y < SCREEN_HEIGHT:
    canvas_surface.set_at((int(x), int(y)), color)


def draw_horizontal_line(start_x, end_x, y, color):
  if y < 0 or y >= SCREEN_HEIGHT:
    return
  if start_x > end_x:
    start_x, end_x = end_x, start_x
  start_x, end_x = max(0, start_x), min(screen_width - 1, end_x)
  if end_x >= start_x:
    canvas_surface.fill(color, (int(start_x), int(y), int(end_x) - int(start_x) + 1, 1))


def draw_midpoint_circle(center_x, center_y, radius, color, filled):
  center_x = round_half_up(center_x)
  center_y = round_half_up(center_y)
  radius = round_half_up(radius)
  x, y, decision = 0, radius, 1 - radius
  while x <= y:
    if filled:
      draw_horizontal_line(center_x - x, center_x + x, center_y + y, color)
      draw_horizontal_line(center_x - x, center_x + x, center_y - y, color)
      draw_horizontal_line(center_x - y, center_x + y, center_y + x, color)
      draw_horizontal_line(center_x - y, center_x + y, center_y - x, color)
    else:
      for offset_x, offset_y in ((x, y), (y, x)):
        draw_pixel(center_x + offset_x, center_y + offset_y, color)
        draw_pixel(center_x - offset_x, center_y + offset_y, color)
        draw_pixel(center_x + offset_x, center_y - offset_y, color)
        draw_pixel(center_x - offset_x, center_y - offset_y, color)
    if decision < 0:
      x += 1
      decision += 2 * x + 1
    else:
      x += 1
      y -= 1
      decision += 2 * x + 1 - 2 * y


def draw_midpoint_ellipse(center_x, center_y, radius_x, radius_y, color, filled):
  center_x = round_half_up(center_x)
  center_y = round_half_up(center_y)
  radius_x = round_half_up(radius_x)
  radius_y = round_half_up(radius_y)
  radius_x_squared, radius_y_squared = radius_x * radius_x, radius_y * radius_y
  x, y = 0, radius_y
  decision = radius_y_squared - radius_x_squared * radius_y + 0.25 * radius_x_squared

  def plot_symmetric_points():
    if filled:
      draw_horizontal_line(center_x - x, center_x + x, center_y + y, color)
      draw_horizontal_line(center_x - x, center_x + x, center_y - y, color)
    else:
      for offset_x, offset_y in ((x, y), (-x, y), (x, -y), (-x, -y)):
        draw_pixel(center_x + offset_x, center_y + offset_y, color)

  while 2 * radius_y_squared * x <= 2 * radius_x_squared * y:
    plot_symmetric_points()
    if decision < 0:
      x += 1
      decision += 2 * radius_y_squared * x + radius_y_squared
    else:
      x += 1
      y -= 1
      decision += 2 * radius_y_squared * x + radius_y_squared - 2 * radius_x_squared * y
  decision = radius_y_squared * (x + 0.5) ** 2 + radius_x_squared * (y - 1) ** 2 - radius_x_squared * radius_y_squared
  while y >= 0:
    plot_symmetric_points()
    if decision > 0:
      y -= 1
      decision += -2 * radius_x_squared * y + radius_x_squared
    else:
      x += 1
      y -= 1
      decision += -2 * radius_x_squared * y + radius_x_squared + 2 * radius_y_squared * x


def draw_parametric_line(start_x, start_y, end_x, end_y, point_count, color):
  for index in range(point_count):
    parameter = index / (point_count - 1)
    draw_pixel(
      round_half_up((1 - parameter) * start_x + parameter * end_x),
      round_half_up((1 - parameter) * start_y + parameter * end_y),
      color,
    )


def hermite_coefficients(start_point, start_slope, end_point, end_slope):
  return (
    2 * start_point + start_slope - 2 * end_point + end_slope,
    -3 * start_point - 2 * start_slope + 3 * end_point - end_slope,
    start_slope,
    start_point,
  )


def evaluate_cubic(coefficients, parameter):
  return ((coefficients[0] * parameter + coefficients[1]) * parameter + coefficients[2]) * parameter + coefficients[3]


def hermite_curve_points(
  start_x, start_y, start_slope_x, start_slope_y, end_x, end_y, end_slope_x, end_slope_y, point_count
):
  coefficients_x = hermite_coefficients(start_x, start_slope_x, end_x, end_slope_x)
  coefficients_y = hermite_coefficients(start_y, start_slope_y, end_y, end_slope_y)
  return [
    (
      evaluate_cubic(coefficients_x, index / (point_count - 1)),
      evaluate_cubic(coefficients_y, index / (point_count - 1)),
    )
    for index in range(point_count)
  ]


def draw_digital_differential_analyzer_line(start_x, start_y, end_x, end_y, color):
  delta_x, delta_y = end_x - start_x, end_y - start_y
  step_count = max(abs(delta_x), abs(delta_y)) or 1
  increment_x, increment_y = delta_x / step_count, delta_y / step_count
  x, y = start_x, start_y
  for _ in range(int(step_count) + 1):
    draw_pixel(round_half_up(x), round_half_up(y), color)
    x += increment_x
    y += increment_y


def draw_bresenham_line(first_x, first_y, second_x, second_y, color):
  start_x, start_y = round_half_up(first_x), round_half_up(first_y)
  end_x, end_y = round_half_up(second_x), round_half_up(second_y)
  is_steep = abs(end_y - start_y) > abs(end_x - start_x)
  if is_steep:
    start_x, start_y, end_x, end_y = start_y, start_x, end_y, end_x
  delta_x, delta_y = abs(end_x - start_x), abs(end_y - start_y)
  step_x = 1 if start_x < end_x else -1
  step_y = 1 if start_y < end_y else -1
  decision, x, y = 2 * delta_y - delta_x, start_x, start_y
  for _ in range(delta_x + 1):
    if is_steep:
      draw_pixel(y, x, color)
    else:
      draw_pixel(x, y, color)
    if decision < 0:
      decision += 2 * delta_y
    else:
      y += step_y
      decision += 2 * (delta_y - delta_x)
    x += step_x


def draw_polygon_outline(points, color):
  for index, start_point in enumerate(points):
    end_point = points[(index + 1) % len(points)]
    draw_bresenham_line(start_point[0], start_point[1], end_point[0], end_point[1], color)


def fill_polygon_scanline(points, color):
  points = [(round_half_up(x), round_half_up(y)) for x, y in points]
  rows = {}
  for index in range(len(points)):
    start_x, start_y = points[index]
    end_x, end_y = points[(index + 1) % len(points)]
    if start_y == end_y:
      continue
    if start_y > end_y:
      start_x, start_y, end_x, end_y = end_x, end_y, start_x, start_y
    inverse_slope = (end_x - start_x) / (end_y - start_y)
    x = start_x
    for y in range(start_y, end_y):
      if 0 <= y < SCREEN_HEIGHT:
        rows.setdefault(y, []).append(x)
      x += inverse_slope
  for y, intersections in rows.items():
    intersections.sort()
    for index in range(0, len(intersections) - 1, 2):
      left = math.ceil(intersections[index])
      right = math.floor(intersections[index + 1])
      if left <= right:
        draw_horizontal_line(left, right, y, color)


def fill_rectangle(x, y, width, height, color):
  fill_polygon_scanline([(x, y), (x + width, y), (x + width, y + height), (x, y + height)], color)


def multiply_matrices(first_matrix, second_matrix):
  return [
    first_matrix[row * 3] * second_matrix[column]
    + first_matrix[row * 3 + 1] * second_matrix[3 + column]
    + first_matrix[row * 3 + 2] * second_matrix[6 + column]
    for row in range(3)
    for column in range(3)
  ]


IDENTITY_MATRIX = [1, 0, 0, 0, 1, 0, 0, 0, 1]
REFLECTION_Y_AXIS_MATRIX = [-1, 0, 0, 0, 1, 0, 0, 0, 1]


def translation_matrix(offset_x, offset_y):
  return [1, 0, offset_x, 0, 1, offset_y, 0, 0, 1]


def scaling_matrix(scale_x, scale_y):
  return [scale_x, 0, 0, 0, scale_y, 0, 0, 0, 1]


def rotation_matrix(angle):
  return [math.cos(angle), -math.sin(angle), 0, math.sin(angle), math.cos(angle), 0, 0, 0, 1]


def shearing_matrix(shear_factor):
  return [1, shear_factor, 0, 0, 1, 0, 0, 0, 1]


def transform_about_fixed_point(matrix, fixed_x, fixed_y):
  return multiply_matrices(
    translation_matrix(fixed_x, fixed_y), multiply_matrices(matrix, translation_matrix(-fixed_x, -fixed_y))
  )


def apply_matrix(matrix, point):
  return (
    matrix[0] * point[0] + matrix[1] * point[1] + matrix[2],
    matrix[3] * point[0] + matrix[4] * point[1] + matrix[5],
  )


def capsule_points(x, y, width, height):
  radius = width / 2
  points = []
  for step in range(7):
    angle = math.pi + math.pi * step / 6
    points.append((x + radius + radius * math.cos(angle), y + radius + radius * math.sin(angle)))
  for step in range(7):
    angle = math.pi * step / 6
    points.append((x + radius + radius * math.cos(angle), y + height - radius + radius * math.sin(angle)))
  return points


def draw_capsule(x, y, width, height, body_color, top_color, facing_direction, velocity_x, velocity_y, hidden=False):
  if hidden:
    return
  base_x, base_y = x + width / 2, y + height
  stretch = 1 + min(0.22, abs(velocity_y) * 0.025)
  reflection = (
    transform_about_fixed_point(REFLECTION_Y_AXIS_MATRIX, base_x, 0) if facing_direction < 0 else IDENTITY_MATRIX
  )
  matrix = multiply_matrices(
    transform_about_fixed_point(scaling_matrix(1 / stretch, stretch), base_x, base_y),
    multiply_matrices(transform_about_fixed_point(shearing_matrix(-velocity_x * 0.06), base_x, base_y), reflection),
  )

  def transform_points(points):
    return [apply_matrix(matrix, point) for point in points]

  fill_polygon_scanline(transform_points(capsule_points(x, y, width, height)), body_color)
  fill_polygon_scanline(transform_points(capsule_points(x + 2, y + 2, width - 4, height / 2)), top_color)
  draw_polygon_outline(transform_points(capsule_points(x, y, width, height)), COLORS["ink"])
  for eye_position in (0.32, 0.7):
    eye_x, eye_y = apply_matrix(matrix, (x + width * eye_position, y + height * 0.32))
    pupil_x, pupil_y = apply_matrix(matrix, (x + width * eye_position + 1.5, y + height * 0.32))
    draw_midpoint_circle(eye_x, eye_y, 3, COLORS["white"], True)
    draw_midpoint_circle(pupil_x, pupil_y, 1, COLORS["ink"], True)


GROUND_Y, LEVEL_END = 240, 2900
MAXIMUM_CAMERA_X = LEVEL_END - 440
GROUND_SEGMENTS = [(0, 560), (640, 1080), (1160, 1650), (1730, 2200), (2280, 2900)]
PLATFORMS = [
  (330, 185, 70),
  (470, 150, 64),
  (720, 190, 80),
  (860, 150, 64),
  (1240, 185, 80),
  (1390, 150, 70),
  (1800, 185, 80),
  (1950, 150, 64),
  (2360, 185, 80),
  (2520, 150, 70),
]
SOLID_BLOCKS = [
  SimpleNamespace(x=start, y=GROUND_Y, width=end - start, height=30) for start, end in GROUND_SEGMENTS
] + [SimpleNamespace(x=x, y=y, width=width, height=8) for x, y, width in PLATFORMS]
SHIP_HOVER_X = hermite_coefficients(-45, 90, 45, 90)
SHIP_HOVER_Y = hermite_coefficients(0, -70, 0, 70)


def rectangles_collide(first, second):
  return (
    first.x < second.x + second.width
    and first.x + first.width > second.x
    and first.y < second.y + second.height
    and first.y + first.height > second.y
  )


def rectangle_hits_circle(rectangle, center_x, center_y, radius):
  nearest_x = max(rectangle.x, min(center_x, rectangle.x + rectangle.width))
  nearest_y = max(rectangle.y, min(center_y, rectangle.y + rectangle.height))
  return math.hypot(center_x - nearest_x, center_y - nearest_y) < radius - 3


class Game:
  def __init__(self):
    self.tick_count = 0
    self.deaths = 0
    self.keys = SimpleNamespace(left=False, right=False, jump=False)
    self.state = "start"
    self.reset_level()

  def reset_level(self):
    self.camera_x = 0
    self.score = 0
    self.finale_frame = 0
    self.end_timer = 0
    self.particles, self.coin_rays = [], []
    self.landing_path_x = self.landing_path_y = None
    self.player = SimpleNamespace(
      x=110,
      y=GROUND_Y - 28,
      width=17,
      height=28,
      velocity_x=0,
      velocity_y=0,
      on_ground=False,
      facing_direction=1,
      is_big=False,
      invincible_frames=80,
    )
    self.ship = SimpleNamespace(x=0, y=0, has_landed=False)
    self.pink_capsule = SimpleNamespace(x=0, y=0, velocity_y=0, is_free=False, width=15, height=24)
    self.coins = [
      SimpleNamespace(x=x, y=y, collected=False)
      for x, y in (
        (365, 170),
        (502, 135),
        (760, 175),
        (892, 135),
        (1280, 170),
        (1425, 135),
        (1840, 170),
        (1982, 135),
        (2400, 170),
        (2555, 135),
        (200, 226),
        (900, 226),
        (1500, 226),
        (2100, 226),
        (2700, 226),
      )
    ]
    self.enemies = [
      SimpleNamespace(
        x=x, y=GROUND_Y - 16, width=22, height=16, minimum_x=minimum_x, maximum_x=maximum_x, direction=1, is_dead=False
      )
      for x, minimum_x, maximum_x in (
        (250, 120, 480),
        (760, 660, 1060),
        (1300, 1180, 1620),
        (1900, 1750, 2170),
        (2450, 2300, 2850),
      )
    ]
    self.saws = [
      SimpleNamespace(x=x, y=y, radius=radius, minimum_x=minimum_x, maximum_x=maximum_x, speed=speed, direction=1)
      for x, y, radius, minimum_x, maximum_x, speed in (
        (900, 226, 14, 830, 1020, 1.1),
        (1450, 226, 14, 1350, 1600, 1.4),
        (2000, 226, 15, 1900, 2150, 1.6),
        (2650, 226, 15, 2480, 2850, 1.8),
      )
    ]
    self.spikes = [SimpleNamespace(x=x, time_offset=index * 37) for index, x in enumerate((500, 780, 1300, 1860, 2380))]
    self.mushrooms = [SimpleNamespace(x=x, y=y, collected=False) for x, y in ((420, 232), (2330, 232))]
    self.update_ship_position()

  def start_playing(self):
    self.reset_level()
    self.state = "play"

  def restart_from_menu(self):
    if self.state == "win":
      self.deaths = 0
    self.start_playing()

  def spike_length(self, spike):
    cycle = (self.tick_count + spike.time_offset) % 180
    if cycle < 80:
      return 0
    if cycle < 100:
      return 22 * (cycle - 80) / 20
    if cycle < 160:
      return 22
    return 22 * (180 - cycle) / 20

  def update_ship_position(self):
    ship = self.ship
    if self.landing_path_x and self.state in ("finale", "win", "over"):
      progress = min(1, self.finale_frame / 150)
      ship.x = evaluate_cubic(self.landing_path_x, progress)
      ship.y = evaluate_cubic(self.landing_path_y, progress)
      ship.has_landed = self.finale_frame >= 150
      return
    progress = 0.5 - 0.5 * math.cos(self.tick_count * 0.02)
    ship.x = self.camera_x + screen_width - 100 + evaluate_cubic(SHIP_HOVER_X, progress)
    ship.y = 62 + evaluate_cubic(SHIP_HOVER_Y, progress)

  def create_sparks(self, x, y, hex_color, amount=8):
    for _ in range(amount):
      angle = random.random() * 6.28
      speed = 1 + random.random() * 2.5
      self.particles.append(
        SimpleNamespace(
          x=x,
          y=y,
          velocity_x=math.cos(angle) * speed,
          velocity_y=math.sin(angle) * speed - 1,
          lifetime=25,
          color=color_from_hex(hex_color),
        )
      )

  def kill_player(self):
    if self.state == "over":
      return
    self.deaths += 1
    play_beep(140, 0.35, "sawtooth", 0.1)
    self.state = "over"

  def hurt_player(self):
    player = self.player
    if player.invincible_frames > 0:
      return
    if player.is_big:
      player.is_big, player.width, player.height = False, 17, 28
      player.x += 2
      player.y += 10
      player.invincible_frames, player.velocity_y = 90, -5
      play_beep(220, 0.2, "square")
      return
    self.kill_player()

  def win_game(self):
    self.state = "win"
    self.end_timer = 42
    play_beep(780, 0.3)
    self.create_sparks(self.pink_capsule.x + 7, self.pink_capsule.y, "#ff4d94", 24)

  def update_physics(self):
    player, keys = self.player, self.keys
    if player.invincible_frames > 0:
      player.invincible_frames -= 1
    if keys.left:
      player.velocity_x -= 0.45
      player.facing_direction = -1
    if keys.right:
      player.velocity_x += 0.45
      player.facing_direction = 1
    if not keys.left and not keys.right:
      player.velocity_x *= 0.8
    player.velocity_x = max(-3.2, min(3.2, player.velocity_x))
    if keys.jump and player.on_ground:
      player.velocity_y, player.on_ground = -8.2, False
      play_beep(480)
    if not keys.jump and player.velocity_y < -3:
      player.velocity_y *= 0.9
    player.velocity_y += 0.36
    player.x += player.velocity_x
    for block in SOLID_BLOCKS:
      if rectangles_collide(player, block):
        if player.velocity_x > 0:
          player.x = block.x - player.width
        elif player.velocity_x < 0:
          player.x = block.x + block.width
        player.velocity_x = 0
    player.x = min(player.x, self.camera_x + screen_width - player.width)
    player.y += player.velocity_y
    player.on_ground = False
    for block in SOLID_BLOCKS:
      if rectangles_collide(player, block):
        if player.velocity_y > 0:
          player.y = block.y - player.height
          player.on_ground = True
        else:
          player.y = block.y + block.height
        player.velocity_y = 0
    if player.y > SCREEN_HEIGHT + 40 or player.x + player.width < self.camera_x:
      self.kill_player()

  def update(self):
    self.tick_count += 1
    tick_count, player = self.tick_count, self.player
    pink_capsule, ship = self.pink_capsule, self.ship
    for particle in self.particles:
      particle.x += particle.velocity_x
      particle.y += particle.velocity_y
      particle.velocity_y += 0.12
      particle.lifetime -= 1
    self.particles = [particle for particle in self.particles if particle.lifetime > 0]
    for ray in self.coin_rays:
      ray.lifetime -= 1
    self.coin_rays = [ray for ray in self.coin_rays if ray.lifetime > 0]
    if self.state not in ("play", "finale"):
      if self.end_timer:
        self.end_timer -= 1
        if self.end_timer % 6 == 0:
          self.create_sparks(pink_capsule.x + 7, pink_capsule.y - 8, "#ff4d94", 5)
      self.update_ship_position()
      return
    if self.state == "play":
      self.camera_x = min(MAXIMUM_CAMERA_X, self.camera_x + 1.4)
      if player.x > self.camera_x + screen_width * 0.6:
        catch_up = (player.x - self.camera_x - screen_width * 0.6) * 0.06
        self.camera_x = min(MAXIMUM_CAMERA_X, self.camera_x + catch_up)
      self.update_ship_position()
      if self.camera_x >= MAXIMUM_CAMERA_X - 0.01:
        self.state, self.finale_frame = "finale", 0
        self.landing_path_x = hermite_coefficients(ship.x, 80, LEVEL_END - 70, 20)
        self.landing_path_y = hermite_coefficients(ship.y, -40, GROUND_Y - 11, 40)
    else:
      self.finale_frame += 1
      self.update_ship_position()
      if self.finale_frame == 150:
        pink_capsule.is_free, pink_capsule.velocity_y = True, 0
        self.create_sparks(ship.x, GROUND_Y - 14, "#94a3b8", 20)
        play_beep(70, 0.6, "sawtooth", 0.15)
      if ship.has_landed and tick_count % 5 == 0:
        self.particles.append(
          SimpleNamespace(
            x=ship.x - 20, y=GROUND_Y - 18, velocity_x=0, velocity_y=-0.8, lifetime=35, color=color_from_hex("#64748b")
          )
        )
    if self.state == "play":
      pink_capsule.x = ship.x - 7 + math.sin(tick_count * 0.1) * 3
      pink_capsule.y = ship.y + 26
    elif not pink_capsule.is_free:
      pink_capsule.x, pink_capsule.y = ship.x - 7, ship.y + 26
    else:
      pink_capsule.velocity_y += 0.36
      floor_y = GROUND_Y - pink_capsule.height
      pink_capsule.y = min(floor_y, pink_capsule.y + pink_capsule.velocity_y)
      if pink_capsule.y >= floor_y:
        pink_capsule.velocity_y = 0
    self.update_physics()
    if self.state == "over":
      return
    player_center = (player.x + player.width / 2, player.y + player.height / 2)
    for coin in self.coins:
      if not coin.collected and math.hypot(coin.x - player_center[0], coin.y - player_center[1]) < 16:
        coin.collected = True
        self.score += 1
        self.coin_rays.append(SimpleNamespace(x=coin.x, y=coin.y, lifetime=12))
        play_beep(880, 0.08)
    for enemy in self.enemies:
      if enemy.is_dead:
        continue
      enemy.x += enemy.direction * 0.9
      if enemy.x < enemy.minimum_x or enemy.x + enemy.width > enemy.maximum_x:
        enemy.direction *= -1
      if rectangles_collide(player, enemy):
        if player.velocity_y > 1 and player.y + player.height - enemy.y < 14:
          enemy.is_dead = True
          player.velocity_y = -6.5
          play_beep(340, 0.1, "square")
          self.create_sparks(enemy.x + 11, enemy.y + 8, "#8a3b2a")
        else:
          self.hurt_player()
          if self.state == "over":
            return
    for saw in self.saws:
      saw.x += saw.direction * saw.speed
      if saw.x - saw.radius < saw.minimum_x or saw.x + saw.radius > saw.maximum_x:
        saw.direction *= -1
      if rectangle_hits_circle(player, saw.x, saw.y, saw.radius):
        self.hurt_player()
        if self.state == "over":
          return
    for spike in self.spikes:
      length = self.spike_length(spike)
      spike_area = SimpleNamespace(x=spike.x, y=GROUND_Y - length, width=30, height=length)
      if length > 6 and rectangles_collide(player, spike_area):
        self.hurt_player()
        if self.state == "over":
          return
    for mushroom in self.mushrooms:
      distance = math.hypot(mushroom.x - (player.x + player.width / 2), mushroom.y - (player.y + player.height / 2))
      if not mushroom.collected and distance < 18:
        mushroom.collected = True
        if not player.is_big:
          player.is_big, player.width, player.height = True, 22, 38
          player.x -= 2
          player.y -= 10
          play_beep(620, 0.16, "triangle")
    if pink_capsule.is_free and rectangles_collide(player, pink_capsule):
      self.win_game()

  def draw_mountain_ridge(self, parallax, base_height, amplitude, seed, fill_color, edge_color, camera_x):
    spacing = 150
    offset = camera_x * parallax
    first_index = math.floor(offset / spacing) - 1
    segment_count = math.ceil(screen_width / spacing) + 3

    def ridge_height(index):
      wave = math.sin(index * 1.7 + seed) + math.sin(index * 0.6 + seed * 2)
      return base_height + amplitude * wave / 2

    points = []
    for index in range(first_index, first_index + segment_count):
      start_x = index * spacing - offset
      points += hermite_curve_points(
        start_x,
        ridge_height(index),
        spacing,
        (ridge_height(index + 1) - ridge_height(index - 1)) / 2,
        start_x + spacing,
        ridge_height(index + 1),
        spacing,
        (ridge_height(index + 2) - ridge_height(index)) / 2,
        8,
      )[:-1]
    top_points = points[:]
    points += [(points[-1][0], SCREEN_HEIGHT + 5), (points[0][0], SCREEN_HEIGHT + 5)]
    fill_polygon_scanline(points, fill_color)
    for start_point, end_point in zip(top_points, top_points[1:]):
      draw_bresenham_line(start_point[0], start_point[1], end_point[0], end_point[1], edge_color)

  def draw_world(self):
    tick_count, player = self.tick_count, self.player
    pink_capsule, ship = self.pink_capsule, self.ship
    camera_x = round_half_up(self.camera_x)
    sunset_amount = min(1, self.camera_x / MAXIMUM_CAMERA_X) * 0.9
    sky_top = linear_interpolate((23, 46, 70), (59, 18, 45), sunset_amount)
    sky_bottom = linear_interpolate((60, 110, 150), (200, 70, 60), sunset_amount)
    for y in range(SCREEN_HEIGHT):
      draw_horizontal_line(0, screen_width - 1, y, mix_colors(sky_top, sky_bottom, y / SCREEN_HEIGHT))
    draw_midpoint_circle(
      screen_width - 90, 50 + sunset_amount * 110, 16, mix_colors((253, 224, 71), (251, 146, 60), sunset_amount), True
    )
    for index in range(6):
      x = (index * 190 + 60 - camera_x * 0.25) % (screen_width + 160) - 80
      y = 34 + (index % 3) * 26
      draw_midpoint_ellipse(x, y, 26, 8, COLORS["cloud"], True)
      draw_midpoint_ellipse(x + 16, y - 6, 16, 7, COLORS["cloud"], True)
      draw_midpoint_ellipse(x - 14, y - 4, 14, 6, COLORS["cloud"], True)
    self.draw_mountain_ridge(0.2, 170, 34, 1, color_from_hex("#35506b"), color_from_hex("#4a6b88"), camera_x)
    self.draw_mountain_ridge(0.45, 200, 26, 5, color_from_hex("#2c6a50"), color_from_hex("#4a9a70"), camera_x)
    for start, end in GROUND_SEGMENTS:
      x, width = start - camera_x, end - start
      if x > screen_width or x + width < 0:
        continue
      fill_rectangle(x, GROUND_Y, width, SCREEN_HEIGHT - GROUND_Y, COLORS["dirt"])
      fill_rectangle(x, GROUND_Y, width, 6, COLORS["grass"])
      draw_bresenham_line(x, GROUND_Y, x + width, GROUND_Y, COLORS["grass_light"])
    for world_x, y, width in PLATFORMS:
      x = world_x - camera_x
      if x > screen_width or x + width < 0:
        continue
      fill_rectangle(x, y, width, 8, COLORS["platform"])
      draw_bresenham_line(x, y, x + width, y, COLORS["platform_top"])
    for spike in self.spikes:
      x = spike.x - camera_x
      if x > screen_width or x < -40:
        continue
      fill_rectangle(x, GROUND_Y - 3, 30, 3, COLORS["dark"])
      cycle = (tick_count + spike.time_offset) % 180
      length = self.spike_length(spike)
      if length == 0 and 60 <= cycle < 80 and tick_count % 6 < 3:
        length = 4
      if length > 0:
        for index in range(3):
          matrix = transform_about_fixed_point(scaling_matrix(1, length), x, GROUND_Y - 3)
          triangle = [
            apply_matrix(matrix, point)
            for point in (
              (x + index * 10, GROUND_Y - 3),
              (x + index * 10 + 10, GROUND_Y - 3),
              (x + index * 10 + 5, GROUND_Y - 4),
            )
          ]
          fill_polygon_scanline(triangle, COLORS["saw"] if length > 6 else COLORS["saw_highlight"])
          draw_polygon_outline(triangle, COLORS["dark"])
    for mushroom in self.mushrooms:
      if mushroom.collected:
        continue
      x = mushroom.x - camera_x
      fill_rectangle(x - 3, mushroom.y, 6, 8, COLORS["stem"])
      draw_midpoint_ellipse(x, mushroom.y, 9, 6, COLORS["red"], True)
      draw_midpoint_circle(x - 3, mushroom.y - 2, 1, COLORS["white"], True)
      draw_midpoint_circle(x + 3, mushroom.y - 1, 1, COLORS["white"], True)
    for coin in self.coins:
      if coin.collected:
        continue
      x = coin.x - camera_x
      draw_midpoint_circle(x, coin.y, 6, COLORS["coin"], True)
      draw_midpoint_circle(x, coin.y, 6, COLORS["coin_outline"], False)
      draw_bresenham_line(x - 2, coin.y + 2, x + 2, coin.y - 2, COLORS["white"])
    for ray in self.coin_rays:
      for index in range(6):
        angle = index * math.pi / 3 + ray.lifetime * 0.2
        distance = 3 + (12 - ray.lifetime) * 1.2
        x = ray.x - camera_x
        draw_digital_differential_analyzer_line(
          x + math.cos(angle) * distance,
          ray.y + math.sin(angle) * distance,
          x + math.cos(angle) * (distance + 4),
          ray.y + math.sin(angle) * (distance + 4),
          COLORS["coin"],
        )
    for enemy in self.enemies:
      if enemy.is_dead:
        continue
      x = enemy.x - camera_x
      draw_midpoint_ellipse(x + 11, enemy.y + 8, 11, 8, COLORS["enemy"], True)
      draw_midpoint_ellipse(x + 11, enemy.y + 8, 11, 8, COLORS["ink"], False)
      draw_midpoint_circle(x + 7, enemy.y + 6, 2, COLORS["white"], True)
      draw_midpoint_circle(x + 15, enemy.y + 6, 2, COLORS["white"], True)
      draw_pixel(round_half_up(x + 8), enemy.y + 6, COLORS["ink"])
      draw_pixel(round_half_up(x + 16), enemy.y + 6, COLORS["ink"])
    for saw in self.saws:
      x = saw.x - camera_x
      if x < -30 or x > screen_width + 30:
        continue
      matrix = transform_about_fixed_point(rotation_matrix(tick_count * 0.15 * saw.direction), x, saw.y)
      points = []
      for index in range(16):
        angle = index * math.pi / 8
        radius = saw.radius * 0.65 if index % 2 else saw.radius
        points.append(apply_matrix(matrix, (x + radius * math.cos(angle), saw.y + radius * math.sin(angle))))
      fill_polygon_scanline(points, COLORS["saw"])
      draw_polygon_outline(points, COLORS["dark"])
      draw_midpoint_circle(x, saw.y, saw.radius * 0.35, COLORS["gray"], True)
      draw_midpoint_circle(x, saw.y, saw.radius * 0.15, COLORS["saw_highlight"], True)
    ship_x, ship_y = ship.x - camera_x, ship.y
    if not ship.has_landed:
      for offset in (-5, 0, 5):
        distance = (tick_count * 3 + offset * 7) % 26
        draw_digital_differential_analyzer_line(
          ship_x - 38 - distance, ship_y + offset, ship_x - 48 - distance, ship_y + offset, COLORS["cloud"]
        )
    if not pink_capsule.is_free:
      draw_parametric_line(ship_x, ship_y + 8, pink_capsule.x + 7 - camera_x, pink_capsule.y + 2, 24, COLORS["gray"])
    draw_midpoint_circle(ship_x + 4, ship_y - 6, 13, COLORS["dome"], True)
    draw_midpoint_circle(ship_x + 4, ship_y - 6, 13, COLORS["cloud"], False)
    draw_midpoint_ellipse(ship_x, ship_y, 34, 10, COLORS["ship"], True)
    draw_midpoint_ellipse(ship_x, ship_y, 34, 10, COLORS["gray"], False)
    for index in range(-2, 3):
      if ship.has_landed:
        light_color = COLORS["dark"]
      elif (tick_count + index * 5) % 16 < 8:
        light_color = COLORS["saw_highlight"]
      else:
        light_color = COLORS["coin"]
      draw_midpoint_circle(ship_x + index * 12, ship_y + 1, 2, light_color, True)
    if not ship.has_landed:
      flame = [(ship_x - 34, ship_y - 2), (ship_x - 48 - random.random() * 8, ship_y + 2), (ship_x - 34, ship_y + 6)]
      fill_polygon_scanline(flame, COLORS["fire"] if tick_count % 4 < 2 else COLORS["coin"])
    draw_capsule(
      pink_capsule.x - camera_x,
      pink_capsule.y,
      pink_capsule.width,
      pink_capsule.height,
      COLORS["pink"],
      COLORS["pink_top"],
      -1,
      0,
      0 if pink_capsule.is_free else math.sin(tick_count * 0.1) * 0.5,
    )
    if not pink_capsule.is_free and tick_count % 150 < 75:
      draw_horizontal_line(
        round_half_up(ship_x) + 10, round_half_up(ship_x) + 12, round_half_up(ship_y) - 26, COLORS["saw_highlight"]
      )
    draw_capsule(
      player.x - camera_x,
      player.y,
      player.width,
      player.height,
      COLORS["blue"],
      COLORS["blue_top"],
      player.facing_direction,
      player.velocity_x,
      player.velocity_y,
      player.invincible_frames > 0 and tick_count % 8 < 4,
    )
    for particle in self.particles:
      x, y = round_half_up(particle.x - camera_x), round_half_up(particle.y)
      draw_horizontal_line(x, x + 1, y, particle.color)
      draw_horizontal_line(x, x + 1, y + 1, particle.color)


FONT_NAMES = "tahoma,segoeui,arial,geezapro,notosansarabic,notonaskharabic,dejavusans"
FONT_CACHE = {}


def get_font(size, bold=False):
  cache_key = (size, bold)
  if cache_key not in FONT_CACHE:
    FONT_CACHE[cache_key] = pygame.font.SysFont(FONT_NAMES, size, bold)
  return FONT_CACHE[cache_key]


class UserInterface:
  def __init__(self):
    self.windowed_size = (960, 540)
    self.is_fullscreen = False
    self.screen = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
    pygame.display.set_caption("Capsule Graphics - كبسولة جرافيكس" if sys.platform == "win32" else "Capsule Graphics")
    self.button_area = pygame.Rect(0, 0, 0, 0)
    self.touch_buttons = {}
    self.show_touch_buttons = False
    self.resize()

  def resize(self):
    global screen_width, canvas_surface
    window_width, window_height = self.screen.get_size()
    screen_width = max(440, round_half_up(SCREEN_HEIGHT * window_width / window_height))
    canvas_surface = pygame.Surface((screen_width, SCREEN_HEIGHT))
    self.scale = min(window_width / screen_width, window_height / SCREEN_HEIGHT)
    self.view_area = pygame.Rect(0, 0, int(screen_width * self.scale), int(SCREEN_HEIGHT * self.scale))
    self.view_area.center = (window_width // 2, window_height // 2)
    radius = max(24, int(31 * self.scale / 2))
    y = window_height - radius - 14
    self.touch_buttons = {
      "left": (20 + radius, y, radius),
      "right": (30 + 3 * radius, y, radius),
      "jump": (window_width - 20 - radius, y, radius),
    }

  def toggle_fullscreen(self):
    self.is_fullscreen = not self.is_fullscreen
    if self.is_fullscreen:
      self.windowed_size = self.screen.get_size()
      self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
      self.screen = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
    self.resize()

  def draw_text(self, text, size, center, color=(248, 250, 252), bold=False):
    image = get_font(size, bold).render(shape_arabic_text(text), True, color)
    window_width = self.screen.get_width()
    if image.get_width() > window_width - 16:
      shrink = (window_width - 16) / image.get_width()
      image = pygame.transform.smoothscale(image, (int(image.get_width() * shrink), int(image.get_height() * shrink)))
    self.screen.blit(image, image.get_rect(center=center))

  def draw_panel(self, area, corner_radius=0, opacity=204):
    panel_surface = pygame.Surface(area.size, pygame.SRCALPHA)
    pygame.draw.rect(panel_surface, (15, 23, 42, opacity), panel_surface.get_rect(), border_radius=corner_radius)
    self.screen.blit(panel_surface, area)

  def draw_overlay(self, rows, button_text):
    window_width, window_height = self.screen.get_size()
    self.draw_panel(pygame.Rect(0, 0, window_width, window_height))
    unit = min(window_height / 540, window_width / 800)
    total_height = sum(row[3] for row in rows) + 60
    y = window_height / 2 - total_height * unit / 2
    for text, size, color, row_height in rows:
      self.draw_text(
        text, max(10, int(size * unit)), (window_width // 2, int(y + row_height * unit / 2)), color, size > 24
      )
      y += row_height * unit
    label = get_font(max(12, int(24 * unit)), True).render(shape_arabic_text(button_text), True, (255, 255, 255))
    self.button_area = pygame.Rect(0, 0, label.get_width() + int(70 * unit), int(50 * unit))
    self.button_area.center = (window_width // 2, int(y + 36 * unit))
    corner_radius = self.button_area.height // 2
    pygame.draw.rect(self.screen, (37, 99, 235), self.button_area, border_radius=corner_radius)
    pygame.draw.rect(self.screen, (255, 255, 255), self.button_area, 2, border_radius=corner_radius)
    self.screen.blit(label, label.get_rect(center=self.button_area.center))

  def render(self, game, paused):
    game.draw_world()
    self.screen.fill((23, 46, 70))
    self.screen.blit(pygame.transform.scale(canvas_surface, self.view_area.size), self.view_area)
    window_width, window_height = self.screen.get_size()
    white, light_blue = (248, 250, 252), (125, 211, 252)
    self.button_area = pygame.Rect(0, 0, 0, 0)
    if game.state != "start":
      if game.state == "play":
        fuel = round_half_up((1 - game.camera_x / MAXIMUM_CAMERA_X) * 100)
        status = f"عملات: {game.score}/{len(game.coins)}  |  وقود السفينة: {fuel}%  |  محاولات: {game.deaths}"
      else:
        status = "نفد وقود السفينة! حرر الكبسولة الوردية"
      size = max(12, min(22, window_height // 32))
      font = get_font(size, True)
      box_width = min(window_width - 8, font.size(shape_arabic_text(status))[0] + 32)
      box = pygame.Rect(0, 8, box_width, font.get_height() + 10)
      box.centerx = window_width // 2
      self.draw_panel(box, box.height // 2)
      self.draw_text(status, size, box.center, bold=True)
    if self.show_touch_buttons and game.state in ("play", "finale"):
      for name, (x, y, radius) in self.touch_buttons.items():
        is_held = getattr(game.keys, name)
        button_surface = pygame.Surface((2 * radius, 2 * radius), pygame.SRCALPHA)
        pygame.draw.circle(
          button_surface, (37, 99, 235, 180) if is_held else (15, 23, 42, 115), (radius, radius), radius
        )
        pygame.draw.circle(button_surface, (255, 255, 255, 150), (radius, radius), radius, 2)
        arrow = radius // 3
        arrow_points = {
          "left": [(radius - arrow, radius), (radius + arrow, radius - arrow), (radius + arrow, radius + arrow)],
          "right": [(radius + arrow, radius), (radius - arrow, radius - arrow), (radius - arrow, radius + arrow)],
          "jump": [(radius, radius - arrow), (radius - arrow, radius + arrow), (radius + arrow, radius + arrow)],
        }[name]
        pygame.draw.polygon(button_surface, white, arrow_points)
        self.screen.blit(button_surface, (x - radius, y - radius))
    summary = f"جمعت {game.score} من {len(game.coins)} عملة | المحاولات الفاشلة: {game.deaths}"
    if game.state == "start":
      rows = [
        ("كبسولة جرافيكس", 44, white, 60),
        ("أنقذ الكبسولة الوردية من السفينة! كل حاجة مرسومة بخوارزميات المادة:", 19, white, 36),
      ]
      rows += [
        (text, 17, light_blue, 27)
        for text in (
          "Midpoint Circle ← العملات، المنشار، الشمس",
          "Midpoint Ellipse ← السحاب، الأعداء، جسم السفينة",
          "Hermite ← التلال + مسار طيران السفينة وهبوطها",
          "Parametric Line / DDA ← حبل السفينة، شرارات العملات، خطوط السرعة",
          "Bresenham ← كل الحواف والخطوط",
          "Scan-line Fill ← الأرض، التلال، الشخصيات، الدبابيس",
          "2D Transformations ← انعكاس وإمالة وتمدد الكبسولة، دوران المنشار، تكبير الدبابيس",
        )
      ]
      rows += [
        ("الأسهم أو WASD للحركة والمسافة للقفز. اقفز فوق الأعداء، والفطر بيكبرك", 17, white, 38),
        ("P إيقاف مؤقت  |  R إعادة  |  M كتم الصوت  |  F11 ملء الشاشة  |  T أزرار", 15, (148, 163, 184), 26),
      ]
      self.draw_overlay(rows, "ابدأ")
    elif game.state == "over":
      result = f"العملات: {game.score} من {len(game.coins)} | المحاولات الفاشلة: {game.deaths}"
      self.draw_overlay([("خسرت!", 44, (248, 113, 113), 66), (result, 20, white, 36)], "حاول تاني")
    elif game.state == "win" and not game.end_timer:
      self.draw_overlay([("كسبت!", 44, (74, 222, 128), 66), (summary, 20, white, 36)], "العب من جديد")
    elif paused:
      self.draw_overlay([("إيقاف مؤقت", 40, white, 66)], "كمل")
    if window_height > window_width:
      self.screen.fill((23, 46, 70))
      self.draw_text("كبر عرض النافذة عشان تلعب", 22, (window_width // 2, window_height // 2), bold=True)
    pygame.display.flip()


def main():
  global sound_is_muted
  user_interface = UserInterface()
  game = Game()
  clock = pygame.time.Clock()
  held_keys = set()
  pointers = {}
  paused = False
  accumulated_time = 0.0

  def touch_button_at(position):
    if user_interface.show_touch_buttons:
      for name, (x, y, radius) in user_interface.touch_buttons.items():
        if math.hypot(position[0] - x, position[1] - y) <= radius:
          return name
    return None

  def press_menu_button(position):
    nonlocal paused
    if user_interface.button_area.collidepoint(position):
      if paused:
        paused = False
      else:
        game.restart_from_menu()

  while True:
    for event in pygame.event.get():
      if event.type == pygame.QUIT:
        pygame.quit()
        return
      if event.type == pygame.VIDEORESIZE and not user_interface.is_fullscreen:
        user_interface.screen = pygame.display.get_surface()
        user_interface.resize()
      elif event.type == pygame.KEYDOWN:
        held_keys.add(event.scancode)
        menu_is_open = game.state in ("start", "over") or (game.state == "win" and not game.end_timer)
        if event.key == pygame.K_F11:
          user_interface.toggle_fullscreen()
        elif event.key == pygame.K_ESCAPE:
          if user_interface.is_fullscreen:
            user_interface.toggle_fullscreen()
          else:
            pygame.quit()
            return
        elif event.scancode == pygame.KSCAN_M:
          sound_is_muted = not sound_is_muted
        elif event.scancode == pygame.KSCAN_T:
          user_interface.show_touch_buttons = not user_interface.show_touch_buttons
        elif event.scancode == pygame.KSCAN_P and game.state in ("play", "finale"):
          paused = not paused
        elif event.scancode == pygame.KSCAN_R and game.state != "start":
          paused = False
          game.restart_from_menu()
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
          if paused:
            paused = False
          elif menu_is_open:
            game.restart_from_menu()
      elif event.type == pygame.KEYUP:
        held_keys.discard(event.scancode)
      elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not getattr(event, "touch", False):
        pointers["mouse"] = touch_button_at(event.pos)
        press_menu_button(event.pos)
      elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        pointers.pop("mouse", None)
      elif event.type in (pygame.FINGERDOWN, pygame.FINGERMOTION):
        user_interface.show_touch_buttons = True
        window_width, window_height = user_interface.screen.get_size()
        position = (event.x * window_width, event.y * window_height)
        pointers[event.finger_id] = touch_button_at(position)
        if event.type == pygame.FINGERDOWN:
          press_menu_button(position)
      elif event.type == pygame.FINGERUP:
        pointers.pop(event.finger_id, None)
      elif event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
        held_keys.clear()
        pointers.clear()
        paused = game.state in ("play", "finale")

    touched = set(pointers.values())
    game.keys.left = bool(held_keys & {pygame.KSCAN_LEFT, pygame.KSCAN_A}) or "left" in touched
    game.keys.right = bool(held_keys & {pygame.KSCAN_RIGHT, pygame.KSCAN_D}) or "right" in touched
    game.keys.jump = bool(held_keys & {pygame.KSCAN_UP, pygame.KSCAN_W, pygame.KSCAN_SPACE}) or "jump" in touched

    accumulated_time += min(100, clock.tick(60))
    step_count = 0
    window_width, window_height = user_interface.screen.get_size()
    while accumulated_time >= 16.67 and step_count < 6:
      accumulated_time -= 16.67
      step_count += 1
      if not paused and window_width >= window_height:
        game.update()
    user_interface.render(game, paused)


if __name__ == "__main__":
  main()