#include "esp_camera.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESPmDNS.h>
#include "esp_http_server.h"

// --- WiFi Credentials (Connect to your Router) ---
const char* ssid = "Fawstech R&D";
const char* password = "R&D@Fawstech";

// --- UDP Settings (Target your Mac) ---
WiFiUDP udp;
const char* serverIP = "172.20.11.121"; // REPLACE with your Mac's IP address
const int udpPort = 4210;

// --- Pins ---
#define SENSOR_RX 13      
#define SENSOR_TX 12
HardwareSerial RadarSerial(2);

// Camera Pins (AI-Thinker Model)
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

int currentDistance = 0;

// --- Camera Stream Handler ---
static esp_err_t stream_handler(httpd_req_t *req) {
    camera_fb_t * fb = NULL;
    esp_err_t res = ESP_OK;
    char part_buf[64];
    httpd_resp_set_type(req, "multipart/x-mixed-replace;boundary=frame");
    while(true) {
        fb = esp_camera_fb_get();
        if (!fb) break;
        size_t hlen = snprintf((char *)part_buf, 64, "\r\n--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", fb->len);
        res = httpd_resp_send_chunk(req, (const char *)part_buf, hlen);
        if(res == ESP_OK) res = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);
        esp_camera_fb_return(fb);
        if(res != ESP_OK) break;
    }
    return res;
}

void setup() {
    Serial.begin(115200);
    RadarSerial.begin(115200, SERIAL_8N1, SENSOR_RX, SENSOR_TX);

    // 1. Initialize Camera
    camera_config_t config;
    config.ledc_channel = LEDC_CHANNEL_0; config.ledc_timer = LEDC_TIMER_0;
    config.pin_d0 = Y2_GPIO_NUM; config.pin_d1 = Y3_GPIO_NUM; config.pin_d2 = Y4_GPIO_NUM;
    config.pin_d3 = Y5_GPIO_NUM; config.pin_d4 = Y6_GPIO_NUM; config.pin_d5 = Y7_GPIO_NUM;
    config.pin_d6 = Y8_GPIO_NUM; config.pin_d7 = Y9_GPIO_NUM; config.pin_xclk = XCLK_GPIO_NUM;
    config.pin_pclk = PCLK_GPIO_NUM; config.pin_vsync = VSYNC_GPIO_NUM; config.pin_href = HREF_GPIO_NUM;
    config.pin_sscb_sda = SIOD_GPIO_NUM; config.pin_sscb_scl = SIOC_GPIO_NUM;
    config.pin_pwdn = PWDN_GPIO_NUM; config.pin_reset = RESET_GPIO_NUM;
    config.xclk_freq_hz = 20000000; config.pixel_format = PIXFORMAT_JPEG;
    config.frame_size = FRAMESIZE_QVGA; config.fb_count = 1; config.jpeg_quality = 12;

    if (esp_camera_init(&config) != ESP_OK) {
        Serial.println("Camera Init Failed");
    }

    // 2. Connect to WiFi Router (STA Mode)
    WiFi.begin(ssid, password);
    Serial.print("Connecting to WiFi");
    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }
    Serial.println("\nWiFi Connected!");
    Serial.print("Camera Stream IP: http://");
    Serial.println(WiFi.localIP());

    // 3. Setup mDNS
    if (MDNS.begin("radar")) {
        Serial.println("mDNS started: http://radar.local");
    }

    // 4. Start HTTP Server
    httpd_config_t s_config = HTTPD_DEFAULT_CONFIG();
    httpd_handle_t stream_httpd = NULL;
    if (httpd_start(&stream_httpd, &s_config) == ESP_OK) {
        httpd_uri_t stream_uri = { .uri = "/stream", .method = HTTP_GET, .handler = stream_handler };
        httpd_register_uri_handler(stream_httpd, &stream_uri);
    }

    udp.begin(udpPort);
    Serial.println("System Ready!");
}

void loop() {
    // Check for Radar data
    while (RadarSerial.available()) {
        String line = RadarSerial.readStringUntil('\n');
        line.trim();

        if (line.startsWith("Range ")) {
            currentDistance = line.substring(6).toInt();
            
            Serial.print("Dist: "); Serial.println(currentDistance);

            // SEND DIRECTLY to Mac IP
            udp.beginPacket(serverIP, udpPort);
            udp.print("DISTANCE:" + String(currentDistance));
            udp.endPacket();
        }
    }
    delay(1); 
}