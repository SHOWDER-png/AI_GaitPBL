// Unit tests for the keypoint jump check (SCRUM-201 follow-up). No camera or model.
#include <cmath>
#include <iostream>
#include <limits>
#include <string>

#include "keypoint_jump.h"

namespace {

int failures = 0;

void check(bool condition, const std::string& description) {
    if (!condition) {
        std::cerr << "FAIL: " << description << '\n';
        ++failures;
    }
}

// A standing person about 500 px tall: shoulders at y=100, ankles at y=500, box 520 px.
Detection person(float dx_left_knee = 0.f, float dx_left_ankle = 0.f) {
    Detection d;
    d.conf = 0.9f;
    d.bbox = cv::Rect2f(500.f, 0.f, 200.f, 520.f);
    d.kpts.assign(17, Landmark{0.f, 0.f, 0.f});
    d.kpts[PoseDetector::L_SHOULDER] = {650.f, 100.f, 0.95f};
    d.kpts[PoseDetector::R_SHOULDER] = {550.f, 100.f, 0.95f};
    d.kpts[PoseDetector::L_HIP] = {640.f, 260.f, 0.95f};
    d.kpts[PoseDetector::R_HIP] = {560.f, 260.f, 0.95f};
    d.kpts[PoseDetector::L_KNEE] = {640.f + dx_left_knee, 380.f, 0.98f};
    d.kpts[PoseDetector::R_KNEE] = {560.f, 380.f, 0.98f};
    d.kpts[PoseDetector::L_ANKLE] = {640.f + dx_left_ankle, 500.f, 0.98f};
    d.kpts[PoseDetector::R_ANKLE] = {560.f, 500.f, 0.98f};
    return d;
}

}  // namespace

int main() {
    using keypoint_jump::Guard;

    {   // First frame has nothing to compare with.
        Guard g;
        Detection d = person();
        const auto r = g.check_and_mask(d, 0.0);
        check(!r.compared, "first frame is not compared");
        check(!r.left.suspect && !r.right.suspect, "first frame never suspect");
    }
    {   // Normal walking motion: 10 px per frame at 30 fps (about 0.6 body heights/s).
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(10.f, 10.f);
        const auto r = g.check_and_mask(b, 33.3);
        check(r.compared, "second frame is compared");
        check(!r.left.suspect, "10 px move in 33 ms is accepted");
        check(b.kpts[PoseDetector::L_KNEE].score > 0.5f, "accepted leg keeps its scores");
    }
    {   // Invented position: left knee jumps 150 px (0.29 body heights) in one frame.
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(150.f, 0.f);
        const auto r = g.check_and_mask(b, 33.3);
        check(r.left.suspect, "150 px knee jump in 33 ms is suspect");
        check(!r.right.suspect, "the other leg is not affected");
        check(b.kpts[PoseDetector::L_KNEE].score == 0.f &&
                  b.kpts[PoseDetector::L_ANKLE].score == 0.f,
              "suspect leg knee and ankle are masked");
        check(b.kpts[PoseDetector::R_KNEE].score > 0.5f, "other leg not masked");
        check(r.left.reason.find("left knee") != std::string::npos, "reason names the joint");
        // The reference stayed at the last accepted frame, so returning there is fine...
        Detection c = person();
        const auto r2 = g.check_and_mask(c, 66.6);
        check(!r2.left.suspect, "returning to the real position is accepted");
        // ...and a frame that stays at the invented position is still caught.
        Detection e = person(150.f, 0.f);
        const auto r3 = g.check_and_mask(e, 99.9);
        check(r3.left.suspect, "staying at the invented position stays suspect");
    }
    {   // Allowed distance grows with time between frames (10 fps: 100 ms -> 0.4 body heights).
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(150.f, 150.f);
        const auto r = g.check_and_mask(b, 100.0);
        check(!r.left.suspect, "150 px over 100 ms is within 0.4 body heights");
        check(std::fabs(r.left.allowed_bh - 0.4f) < 1e-4f, "allowed = 4.0 bh/s * 0.1 s");
    }
    {   // A long gap gives no reference: accept and restart.
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(300.f, 300.f);
        const auto r = g.check_and_mask(b, 1000.0);
        check(!r.compared && !r.left.suspect, "gap > 250 ms is not compared");
    }
    {   // Broken clock and malformed input reset the guard instead of flagging.
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(300.f, 0.f);
        const auto r = g.check_and_mask(b, std::numeric_limits<double>::quiet_NaN());
        check(!r.compared && !r.left.suspect, "NaN time resets");
        Detection c = person(300.f, 0.f);
        const auto r2 = g.check_and_mask(c, -5.0);
        check(!r2.compared, "after a reset there is no reference");
        Detection bad;
        bad.kpts.resize(5);
        const auto r3 = g.check_and_mask(bad, 10.0);
        check(!r3.compared, "fewer than 17 keypoints: no check, no crash");
    }
    {   // Low-confidence keypoints are neither compared nor remembered.
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 0.0);
        Detection b = person(200.f, 200.f);
        b.kpts[PoseDetector::L_KNEE].score = 0.2f;
        b.kpts[PoseDetector::L_ANKLE].score = 0.2f;
        const auto r = g.check_and_mask(b, 33.3);
        check(!r.left.suspect, "unreliable joints are left to the confidence gate");
    }
    {   // Time going backwards is not compared.
        Guard g;
        Detection a = person();
        g.check_and_mask(a, 100.0);
        Detection b = person(200.f, 0.f);
        const auto r = g.check_and_mask(b, 50.0);
        check(!r.compared && !r.left.suspect, "time going backwards is not compared");
    }

    if (failures == 0) std::cout << "keypoint_jump_tests: all passed\n";
    return failures == 0 ? 0 : 1;
}
