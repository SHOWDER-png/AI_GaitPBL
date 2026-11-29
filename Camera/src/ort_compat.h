#pragma once
// ONNX Runtime API selection.
//
// The FRDM-i.MX95 image ships libonnxruntime 1.23 (C API level 23) without headers, and the
// headers available for the native build are newer. The C API table only grows, so newer
// headers work with an older library as long as the program asks the library for the older
// table. Building with -DGAIT_ORT_API_VERSION=23 (CMake also defines ORT_API_MANUAL_INIT)
// makes gait_ort::init() do that; without it the headers' default static init is used.
#include <onnxruntime_cxx_api.h>

#include <stdexcept>
#include <string>

namespace gait_ort {

// Safe to call more than once. Throws if the library does not provide the requested level.
inline void init() {
#if defined(GAIT_ORT_API_VERSION)
    static const OrtApi* api = OrtGetApiBase()->GetApi(GAIT_ORT_API_VERSION);
    if (api == nullptr) {
        throw std::runtime_error("ONNX Runtime library " +
                                 std::string(OrtGetApiBase()->GetVersionString()) +
                                 " does not provide C API level " +
                                 std::to_string(GAIT_ORT_API_VERSION));
    }
    Ort::InitApi(api);
#endif
}

}  // namespace gait_ort
