import { Modal } from "react-native";
import { SignIn } from "./SignIn";

export const SignInSheet = ({ email, onClose }: { email?: string; onClose: () => void }) => (
  <Modal animationType="slide" onRequestClose={onClose}><SignIn email={email} onDone={onClose} onCancel={onClose} /></Modal>
);
