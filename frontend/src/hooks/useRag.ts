import { useMutation } from "@tanstack/react-query";
import { askQuestion } from "../api/ragApi";

export function useAskQuestion() {
  return useMutation({ mutationFn: askQuestion });
}
