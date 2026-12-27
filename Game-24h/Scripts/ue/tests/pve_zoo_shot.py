import unreal, shot
def main():
    yield from shot.take("Work/shots/zoo1.png", (-5200, 800, 500), (-1000, 1500, 700), fov=80)
    yield from shot.take("Work/shots/zoo2.png", (-3600, 4093, 300), (-1000, 4093, 900), fov=80)
