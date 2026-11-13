import js from '@eslint/js';
import tseslint from 'typescript-eslint';
export default tseslint.config({ignores:['dist/**']},js.configs.recommended,...tseslint.configs.recommended,{languageOptions:{globals:{fetch:'readonly',AbortController:'readonly',document:'readonly',window:'readonly',Response:'readonly'}}});
