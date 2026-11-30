set_param general.maxThreads 1
create_project -in_memory -part xck26-sfvc784-2LV-c
read_verilog triv.v
synth_design -top triv -part xck26-sfvc784-2LV-c -mode out_of_context
set f [open sites.csv w]
foreach s [get_sites -filter {SITE_TYPE =~ SLICE*}] {
  puts $f "$s,[get_property SITE_TYPE $s],[get_property CLOCK_REGION $s]"
}
close $f
