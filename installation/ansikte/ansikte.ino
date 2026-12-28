// The LED matrix of the Arduino UNO Q shows what MAX Lite sends, and nothing else.
// The faces are drawn in backend/src/max_lite/matrix.py.
#include <Arduino_LED_Matrix.h>
#include <Arduino_RouterBridge.h>
#include <vector>

const size_t DOTS = 13 * 8;
const unsigned long QUIET_MS = 60000;  // MAX Lite repeats itself more often than this

Arduino_LED_Matrix matrix;
uint8_t dots[DOTS] = {0};
unsigned long heard = 0;
bool lit = false;

// Called from loop(), so nothing else draws at the same time.
bool ansikte(std::vector<uint8_t> frame) {
  if (frame.size() != DOTS) return false;
  memcpy(dots, frame.data(), DOTS);
  matrix.draw(dots);
  heard = millis();
  lit = true;
  return true;
}

void setup() {
  matrix.begin();
  matrix.setGrayscaleBits(3);
  matrix.draw(dots);
  Bridge.begin();
  Bridge.provide_safe("ansikte", ansikte);
}

void loop() {
  if (lit && millis() - heard > QUIET_MS) {  // MAX Lite is stopped
    memset(dots, 0, DOTS);
    matrix.draw(dots);
    lit = false;
  }
  delay(5);
}
