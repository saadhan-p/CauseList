import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

/**
 * Tracks in-app route history so mobile header Back / Forward buttons
 * know when they can navigate backward or forward.
 */
export function useMobileHistory() {
  const location = useLocation();
  const navigate = useNavigate();
  const fullPath = `${location.pathname}${location.search}`;

  const historyRef = useRef<string[]>([fullPath]);
  const indexRef = useRef<number>(0);
  const isManualNavRef = useRef<boolean>(false);

  const [canGoBack, setCanGoBack] = useState(false);
  const [canGoForward, setCanGoForward] = useState(false);

  useEffect(() => {
    if (isManualNavRef.current) {
      isManualNavRef.current = false;
      setCanGoBack(indexRef.current > 0);
      setCanGoForward(indexRef.current < historyRef.current.length - 1);
      return;
    }

    const current = historyRef.current[indexRef.current];
    if (current !== fullPath) {
      const nextHistory = historyRef.current.slice(0, indexRef.current + 1);
      nextHistory.push(fullPath);
      historyRef.current = nextHistory;
      indexRef.current = nextHistory.length - 1;
    }

    setCanGoBack(indexRef.current > 0);
    setCanGoForward(indexRef.current < historyRef.current.length - 1);
  }, [fullPath]);

  function goBack() {
    if (indexRef.current > 0) {
      isManualNavRef.current = true;
      indexRef.current -= 1;
      setCanGoBack(indexRef.current > 0);
      setCanGoForward(indexRef.current < historyRef.current.length - 1);
      navigate(-1);
    }
  }

  function goForward() {
    if (indexRef.current < historyRef.current.length - 1) {
      isManualNavRef.current = true;
      indexRef.current += 1;
      setCanGoBack(indexRef.current > 0);
      setCanGoForward(indexRef.current < historyRef.current.length - 1);
      navigate(1);
    }
  }

  return { canGoBack, canGoForward, goBack, goForward };
}
