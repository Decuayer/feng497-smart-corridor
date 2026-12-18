import type { useCameraStream } from "./useCameraStream";
import type { useTrafficStream } from "./useTrafficStream";

/** What the shell's two WebSocket hooks return; the tabs get them as props (one subscription). */
export type TrafficStream = ReturnType<typeof useTrafficStream>;
export type CameraStream = ReturnType<typeof useCameraStream>;
