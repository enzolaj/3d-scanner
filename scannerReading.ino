// 3D Arc Scanner Control Program

#include <Servo.h>
#include <stdint.h>  // for standard integer types like uint16_t
#include <math.h>    // for the pow() function
#include <algorithm> // for the std::sort() function

/*!
Defines the hardware pinout and operational parameters for the scanner.
These parameters are declared as `const` variables to allow for easy
tuning of the scanner's physical behavior without altering the core
control logic. Using specific integer types like `uint8_t` is a
memory optimization practice for embedded systems, as it allocates
only the necessary number of bits for the variable's expected range.
The validation range is used to filter out sensor readings that are
physically impossible (e.g., too close or too far), which often
result from environmental interference or specular reflection.
*/
const uint8_t PAN_SERVO_PIN = 9;   // pwm pin for the horizontal (pan) servo
const uint8_t ARC_SERVO_PIN = 10;  // pwm pin for the vertical (arc) servo
const uint8_t SENSOR_PIN = A0;     // analog pin for the distance sensor

const uint16_t PAN_ANGLE_MIN = 0;   // starting angle for the horizontal sweep
const uint16_t PAN_ANGLE_MAX = 0;   // ending angle for the horizontal sweep
const uint16_t ARC_ANGLE_MIN = 10;  // bottom angle for the vertical sweep
const uint16_t ARC_ANGLE_MAX = 178; // top angle for the vertical sweep
const uint16_t ARC_ANGLE_STEP = 1;  // angular resolution for each arc step
const uint16_t PAN_ANGLE_STEP = 1;  // angular resolution for each pan step
const uint32_t SETTLE_TIME_MS = 5;  // ms to wait for servos to physically stabilize

const float MIN_VALID_DISTANCE_CM = 1.0f; // minimum valid distance to log
const float MAX_VALID_DISTANCE_CM = 10.0f;// maximum valid distance to log

// forward declarations for all functions to avoid compile-time errors
void setup();
void loop();
float readSensor();

/*!
These variables store the current position and direction of the scanner's
servos. They are declared globally because their state must persist
across multiple iterations of the `loop()` function. This is fundamental
to how the state machine operates, as each pass through the loop reads
the current state, makes a small change (e.g., increments an angle),
and then writes the new state back to these variables.
*/
Servo panServo;
Servo arcServo;
uint16_t current_pan_angle = PAN_ANGLE_MIN;
uint16_t current_arc_angle = ARC_ANGLE_MIN;
int8_t   arc_scan_direction = 1;         // used to reverse arc direction for snake pattern
uint32_t last_action_time = 0;
bool     is_scan_complete = false;

/*!
 @brief   Initializes hardware, performs a handshake with the host computer, and moves to the starting position.
 @note    The `setup()` function runs only once upon reset. It establishes serial
          communication and then enters a `while` loop, effectively pausing the
          program until it receives a specific start character ('S') from the Python
          script. This handshake protocol is critical to prevent data loss, as it
          ensures the host computer is connected and actively listening before the
          scanner begins its motion and data transmission. After the handshake, the
          servos are moved to their initial positions and a delay is used to allow
          the user to verify the physical setup before the scan begins.
*/
void setup() {
  Serial.begin(9600); // start serial port at 9600 baud

  // wait for the 'S' start character from the python script
  while (true) {
    if (Serial.available() > 0) {
      if (Serial.read() == 'S') {
        break; // exit loop once 'S' is received
      }
    }
  }

  // attach servo objects to their physical pins
  panServo.attach(PAN_SERVO_PIN);
  arcServo.attach(ARC_SERVO_PIN);

  // move servos to the initial scan position
  panServo.write(current_pan_angle);
  arcServo.write(current_arc_angle);

  delay(5000); // give user time to position the object

  // send the csv header to the python script
  Serial.println("pan_angle,arc_angle,distance_cm");
  last_action_time = millis(); // initialize the timer for the main loop
}


/*!
 @brief   Executes the main control loop for the scanner.
 @note    This loop implements a non-blocking state machine. The `millis()` function
          returns the value of a free-running hardware timer. By subtracting the
          last action's timestamp from the current time, we can measure elapsed
          time without halting the CPU with `delay()`. This non-blocking approach
          is essential for a responsive system. Inside the loop, the scanner takes
          a reading, transmits the data, and then calculates and moves to the next
          position in its "snake" pattern. The logical arc angle is calculated as
          `90 - current_arc_angle` to transform the servo's physical coordinate
          system (where 0 is at the side) to a more intuitive mathematical system
          (where 0 is horizontal and positive is up).
*/
void loop() {
  if (is_scan_complete) {
    return; // stop doing anything if the scan is finished
  }

  // check if enough time has passed to perform the next step
  if (millis() - last_action_time >= SETTLE_TIME_MS) {
    
    float distance = readSensor(); // get a filtered sensor reading

    // only send data if the reading was within our valid range
    if (distance > 0.0f) {
      
      // convert the servo's physical angle to a logical one for easier math in python
      float logical_arc_angle = 90.0f - current_arc_angle;

      Serial.print(current_pan_angle * 2); // pan angle is doubled due to 2:1 gear ratio
      Serial.print(",");
      Serial.print(logical_arc_angle);     // send the corrected logical angle
      Serial.print(",");
      Serial.println(distance);
    }

    // calculate the next vertical position
    current_arc_angle += (ARC_ANGLE_STEP * arc_scan_direction);

    // check if we're at the end of a vertical sweep (the snake pattern logic)
    if (current_arc_angle >= ARC_ANGLE_MAX || current_arc_angle <= ARC_ANGLE_MIN) {
      arc_scan_direction *= -1; // reverse the direction of the arc sweep

      // clamp the angle to the exact boundary to prevent overshooting
      if (current_arc_angle >= ARC_ANGLE_MAX) {
        current_arc_angle = ARC_ANGLE_MAX;
      } else {
        current_arc_angle = ARC_ANGLE_MIN;
      }
      
      current_pan_angle += PAN_ANGLE_STEP; // move the pan servo one step horizontally
      panServo.write(current_pan_angle);
    }

    // command the arc servo to its next position
    arcServo.write(current_arc_angle);

    // check if we have completed the full horizontal sweep
    if (current_pan_angle > PAN_ANGLE_MAX) {
      is_scan_complete = true;
      Serial.println("SCAN_COMPLETE"); // tell python we're done
      panServo.detach(); // detach servos to save power and allow manual movement
      arcServo.detach();
    }
    
    last_action_time = millis(); // reset the timer for the next step
  }
}

/*!
 @brief   Acquires and filters a sensor reading to produce a stable distance value.
 @note    This function implements a median filter to reduce noise. It takes 5
          rapid `analogRead()` samples, sorts them, and returns the middle value.
          This is more robust than simple averaging because it is not skewed by
          a single extreme outlier reading. After the median is found, the raw
          value is converted to centimeters using the power function derived
          during calibration. Finally, the function checks if the calculated
          distance is within the valid physical range. If it's outside this
          range, a sentinel value of -1.0 is returned, signaling to the main
          loop that this data point should be discarded.
*/
float readSensor() {
  // take 5 quick readings
  uint16_t samples[5];
  for (int i = 0; i < 5; ++i) {
    samples[i] = analogRead(SENSOR_PIN);
  }

  // sort them from smallest to largest
  std::sort(samples, samples + 5);

  // the median is just the middle element of the sorted array
  float median_raw_value = samples[5 / 2];

  // convert the raw adc value to cm using our calibration equation
  float distance_cm =  1548.8f * pow(median_raw_value, -1.107f);

  // check if the calculated distance is physically plausible
  if (distance_cm > MAX_VALID_DISTANCE_CM || distance_cm < MIN_VALID_DISTANCE_CM) {
    return -1.0f; // if not, return -1.0 to signal an invalid reading
  }

  return distance_cm; // otherwise, return the good measurement
}