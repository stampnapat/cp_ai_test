import { useOutletContext } from "react-router-dom";
import type { User } from "./api";

export type Viewer = { users: User[]; userId: number };
export const useViewer = () => useOutletContext<Viewer>();
