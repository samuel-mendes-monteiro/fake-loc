export type State =
  | "sem_aparelho"
  | "escolhendo_aparelho"
  | "conectando_tunel"
  | "montando_imagem"
  | "pronto"
  | "localizacao_ativa"
  | "erro";

export interface Device {
  udid: string;
  name: string;
  model: string;
  ios_version: string;
}

export interface Loc {
  lat: number;
  lon: number;
}

export interface ErrorBody {
  code: string;
  message: string;
  action: string | null;
}

export interface Status {
  state: State;
  device: Device | null;
  location: Loc | null;
  error: ErrorBody | null;
  candidates: Device[];
  last_applied: Loc | null;
}

export interface Favorite {
  id: string;
  name: string;
  lat: number;
  lon: number;
}

export interface Place {
  name: string;
  lat: number;
  lon: number;
}
