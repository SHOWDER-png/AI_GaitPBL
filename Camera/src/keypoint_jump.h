#pragma once
// Keypoint jump check (SCRUM-201 follow-up).
//
// Measured in SCRUM-201: when one leg is hidden behind the other, YOLOv8n-pose still reports
// that leg at 0.96-1.00 confidence and invents its position (4-32 px off on the fixtures), so a
// confidence threshold cannot see it. What does give it away is motion: an invented knee or
// ankle snaps to a new place between two frames faster than a real leg can move.
//
// Rule, per leg, between two consecutive frames with a person:
//   allowed = max(min_jump_bh, max_speed_bh_per_s * dt_s) * person_height_px
//   a knee or ankle that moved further than `allowed` marks the leg SUSPECT for this frame.
// A suspect leg's knee and ankle scores are set to 0, so the quality gate and compute_gait
// treat the leg as hidden and the occlusion fallback holds its last real values.
//
// Speeds are in person heights per second so the rule does not depend on distance to the
// camera. The ankle of a walking adult moves at up to about 2.5 body heights/s in swing; the
// default 4.0 leaves margin. The reference positions are only replaced by accepted (non-suspect)
// frames, so one invented frame cannot drag the reference with it. If the reference is older
// than max_gap_ms the leg is accepted and becomes the new reference (nothing to compare with).
//
// Header-only, no OpenCV calls; tested by tests/keypoint_jump_tests.cpp.
#include <cmath>
#include <string>

#include "pose_detector.h"

namespace keypoint_jump {

struct Config {
    float max_speed_bh_per_s = 4.0f;  // fastest believable knee/ankle speed, person heights/s
    float min_jump_bh = 0.08f;        // never flag moves smaller than this (detector jitter)
    double max_gap_ms = 250.0;        // longer gaps: no comparison, start a new reference
    float keypoint_conf_min = 0.5f;   // only reliable keypoints are compared / remembered
};

struct LegCheck {
    bool suspect = false;
    float jump_bh = 0.f;              // largest knee/ankle move this frame, in person heights
    float allowed_bh = 0.f;
    std::string reason;               // "" when not suspect
};

struct Result {
    LegCheck left;
    LegCheck right;
    bool compared = false;            // false when there was no recent reference
};

class Guard {
public:
    explicit Guard(Config config = Config{}) : config_(config) {}

    // Checks `detection` against the last accepted frame and, for each suspect leg, sets the
    // knee and ankle scores to 0 in place. now_ms: capture time on one monotonic clock.
    Result check_and_mask(Detection& detection, double now_ms) {
        Result result;
        if (detection.kpts.size() < 17 || !std::isfinite(now_ms)) {
            reset();
            return result;
        }
        const float height_px = person_height_px(detection);
        if (!(height_px > 1.f)) {
            reset();
            return result;
        }
        const bool have_ref = have_ && now_ms >= ref_ms_ && (now_ms - ref_ms_) <= config_.max_gap_ms;
        const double dt_s = have_ref ? (now_ms - ref_ms_) / 1000.0 : 0.0;
        const float allowed_bh =
            std::max(config_.min_jump_bh, static_cast<float>(config_.max_speed_bh_per_s * dt_s));
        result.compared = have_ref;

        result.left = check_leg(detection, true, have_ref, allowed_bh, height_px);
        result.right = check_leg(detection, false, have_ref, allowed_bh, height_px);

        // Remember accepted legs only; mask suspect ones.
        for (bool left : {true, false}) {
            const LegCheck& leg = left ? result.left : result.right;
            Ref& ref = left ? left_ : right_;
            const int knee = left ? PoseDetector::L_KNEE : PoseDetector::R_KNEE;
            const int ankle = left ? PoseDetector::L_ANKLE : PoseDetector::R_ANKLE;
            if (leg.suspect) {
                detection.kpts[knee].score = 0.f;
                detection.kpts[ankle].score = 0.f;
            } else {
                remember(ref, detection.kpts[knee], detection.kpts[ankle], height_px);
            }
        }
        have_ = true;
        ref_ms_ = now_ms;
        return result;
    }

    // Call when there is no person in the frame (or after a camera restart).
    void reset() {
        have_ = false;
        left_ = Ref{};
        right_ = Ref{};
    }

    const Config& config() const { return config_; }

private:
    struct Point {
        bool valid = false;
        float x = 0.f, y = 0.f;
    };
    struct Ref {
        Point knee, ankle;
    };

    static float person_height_px(const Detection& d) {
        // Shoulder-to-ankle span when visible, else the box height (box is in pixels).
        float top = 1e9f, bottom = -1e9f;
        for (int id : {PoseDetector::L_SHOULDER, PoseDetector::R_SHOULDER, PoseDetector::L_ANKLE,
                       PoseDetector::R_ANKLE}) {
            const Landmark& p = d.kpts[id];
            if (p.score >= 0.5f && std::isfinite(p.y)) {
                top = std::min(top, p.y);
                bottom = std::max(bottom, p.y);
            }
        }
        const float span = bottom - top;
        if (span > 1.f && std::isfinite(d.bbox.height) && d.bbox.height > span)
            return d.bbox.height;  // the box also covers the head
        if (span > 1.f) return span / 0.8f;  // shoulders to ankles is about 80 % of height
        return d.bbox.height;
    }

    bool reliable(const Landmark& p) const {
        return std::isfinite(p.x) && std::isfinite(p.y) && p.score >= config_.keypoint_conf_min;
    }

    void remember(Ref& ref, const Landmark& knee, const Landmark& ankle, float) const {
        ref.knee = reliable(knee) ? Point{true, knee.x, knee.y} : Point{};
        ref.ankle = reliable(ankle) ? Point{true, ankle.x, ankle.y} : Point{};
    }

    LegCheck check_leg(const Detection& d, bool left, bool have_ref, float allowed_bh,
                       float height_px) const {
        LegCheck leg;
        leg.allowed_bh = allowed_bh;
        if (!have_ref) return leg;
        const Ref& ref = left ? left_ : right_;
        const int knee = left ? PoseDetector::L_KNEE : PoseDetector::R_KNEE;
        const int ankle = left ? PoseDetector::L_ANKLE : PoseDetector::R_ANKLE;
        const char* side = left ? "left" : "right";
        auto move_bh = [&](const Point& before, const Landmark& now) -> float {
            if (!before.valid || !reliable(now)) return 0.f;
            return std::hypot(now.x - before.x, now.y - before.y) / height_px;
        };
        const float knee_bh = move_bh(ref.knee, d.kpts[knee]);
        const float ankle_bh = move_bh(ref.ankle, d.kpts[ankle]);
        leg.jump_bh = std::max(knee_bh, ankle_bh);
        if (leg.jump_bh > allowed_bh) {
            leg.suspect = true;
            leg.reason = std::string(side) + (knee_bh >= ankle_bh ? " knee" : " ankle") +
                         " jumped " + std::to_string(static_cast<int>(leg.jump_bh * 100.f)) +
                         "% of body height";
        }
        return leg;
    }

    Config config_;
    bool have_ = false;
    double ref_ms_ = 0.0;
    Ref left_, right_;
};

}  // namespace keypoint_jump
