# Source from a batch script:  source pick-env.sh "10.0:env-for-blackwell" "default-env"
# Each rule "CAP:ENV" activates ENV when the GPU's compute capability >= CAP; the last
# argument without a colon is the fallback. Requires `conda activate` to work (set it up
# before sourcing, e.g. `source <miniforge>/etc/profile.d/conda.sh`).
_rk_cap=$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader 2>/dev/null | head -1 | tr -d ' ')
_rk_env=""
for _rk_rule in "$@"; do
  case "$_rk_rule" in
    *:*)
      _rk_min=${_rk_rule%%:*}
      if [ -z "$_rk_env" ] && [ -n "$_rk_cap" ] && awk -v a="$_rk_cap" -v b="$_rk_min" 'BEGIN{exit !(a+0 >= b+0)}'; then
        _rk_env=${_rk_rule#*:}
      fi ;;
    *) [ -z "$_rk_env" ] && _rk_env=$_rk_rule ;;
  esac
done
echo "pick-env: GPU compute capability ${_rk_cap:-unknown} -> conda env ${_rk_env:-none}"
[ -n "$_rk_env" ] && conda activate "$_rk_env"
unset _rk_cap _rk_rule _rk_min
