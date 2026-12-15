/** Shared loader so the intro can start downloading the WebGL code before it paints. */
export const loadHoloMosaic = () => import("./HoloMosaic")
export const preloadHoloMosaic = () => void loadHoloMosaic()
