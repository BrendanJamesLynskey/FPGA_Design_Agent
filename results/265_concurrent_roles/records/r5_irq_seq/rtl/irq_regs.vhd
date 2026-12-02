library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity irq_regs is
  port (
    clk       : in  std_logic;
    rst       : in  std_logic;
    bus_we    : in  std_logic;
    bus_re    : in  std_logic;
    bus_addr  : in  std_logic_vector(2 downto 0);
    bus_wdata : in  std_logic_vector(31 downto 0);
    bus_rdata : out std_logic_vector(31 downto 0);
    irq_in    : in  std_logic_vector(3 downto 0);
    irq_out   : out std_logic);
end entity irq_regs;

architecture rtl of irq_regs is
  signal enable  : std_logic := '0';
  signal pending : std_logic_vector(3 downto 0) := (others => '0');
  signal mask    : std_logic_vector(3 downto 0) := (others => '0');
  signal hit     : std_logic_vector(3 downto 0);
  signal rd_ctrl, rd_stat, rd_mask, rd_id : std_logic_vector(31 downto 0);
  constant ID_VALUE : std_logic_vector(31 downto 0) := x"A5000001";
begin

  process (clk)
  begin
    if rising_edge(clk) then
      if rst = '1' then
        enable  <= '0';
        pending <= (others => '0');
        mask    <= (others => '0');
      else
        -- new event wins over clear: set has priority for every bit
        if bus_we = '1' and bus_addr = "001" then
          pending <= irq_in or (pending and not bus_wdata(3 downto 0));
        else
          pending <= irq_in or pending;
        end if;
        if bus_we = '1' and bus_addr = "000" then
          enable <= bus_wdata(0);
        end if;
        if bus_we = '1' and bus_addr = "010" then
          mask <= bus_wdata(3 downto 0);
        end if;
      end if;
    end if;
  end process;

  rd_ctrl <= (31 downto 1 => '0') & enable;
  rd_stat <= (31 downto 4 => '0') & pending;
  rd_mask <= (31 downto 4 => '0') & mask;
  rd_id   <= ID_VALUE;

  -- read mux: 0 when bus_re low and for index 4 to 7
  bus_rdata <= (others => '0') when bus_re = '0' else
               rd_ctrl when bus_addr = "000" else
               rd_stat when bus_addr = "001" else
               rd_mask when bus_addr = "010" else
               rd_id   when bus_addr = "011" else
               (others => '0');

  hit     <= pending and mask;
  irq_out <= enable and (hit(0) or hit(1) or hit(2) or hit(3));

end architecture rtl;
