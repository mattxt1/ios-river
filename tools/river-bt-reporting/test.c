#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "bsd/dev/river_bt_reporting.h"

int main(void) {
 for (unsigned original = 0; original < 256; original++) {
  struct river_bt_reporting state = {0};
  uint8_t event[71] = {4, 14, 68, 1, 2, 16, 0};
  event[RIVER_BT_REPORTING_OCTET] = original;
  assert(river_bt_reporting_event(&state, event, 70) == -1);
  assert(!state.local && event[RIVER_BT_REPORTING_OCTET] == original);
  struct river_bt_reporting proposed = state;
  assert(river_bt_reporting_event(&proposed, event, sizeof(event)) == (int)original);
  assert(!state.local);
  state = proposed;
  assert(state.local == ((original & 12) == 0));
  assert(event[RIVER_BT_REPORTING_OCTET] == (state.local ? original | 12 : original));
  uint8_t read[] = {1, 0x5a, 0x0c, 0};
  uint8_t write[] = {1, 0x5b, 0x0c, 1, 0};
  uint8_t reply[8], next;
  for (unsigned value = 0; value < 256; value++) {
   write[4] = value;
   unsigned length = river_bt_reporting_reply(&state, write, sizeof(write), 2, reply, &next);
   assert(length == (state.local ? 7u : 0u));
   if (!state.local) continue;
   assert(reply[0] == 4 && reply[1] == 14 && reply[2] == 4 && reply[3] == 2);
   assert(reply[4] == 0x5b && reply[5] == 0x0c);
   assert(reply[6] == (value > 1 ? 0x12 : 0));
   assert(next == (value > 1 ? state.value : value));
   assert(river_bt_reporting_reply(&state, read, sizeof(read), 1, reply, &next) == 8);
   assert(reply[6] == 0 && reply[7] == state.value);
   if (value <= 1) state.value = value;
  }
  uint8_t reset[] = {4, 14, 4, 1, 3, 0x0c, 1};
  assert(river_bt_reporting_event(&state, reset, sizeof(reset)) == -1);
  assert(state.local == proposed.local);
  reset[6] = 0;
  assert(river_bt_reporting_event(&state, reset, sizeof(reset)) == -1);
  assert(state.local == proposed.local && state.value == 0);
 }
 puts("PASS: 256 physical bitmaps, 65,536 writes, readback, retry and reset");
}
